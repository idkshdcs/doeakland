from __future__ import annotations
import base64, hashlib, hmac, json, os, sqlite3, time, uuid
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from urllib.parse import urlparse
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import AliasChoices, BaseModel, Field
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

PRODUCT_REPOS = {"doeakland":"https://github.com/idkshdcs/doeakland","ziplang":"https://github.com/idkshdcs/ziplang"}
DB_PATH = Path(os.environ.get("DOEAKLAND_ISSUER_DB", "./issuer.sqlite3"))
TOKEN_DAYS = 30
app = FastAPI(title="Doeakland / ZipLang Key Issuer", version="1.0.0")

class IssueRequest(BaseModel):
    product: Literal["doeakland","ziplang"] = Field(validation_alias=AliasChoices("product","Product"))
    repository_url: str = Field(min_length=20,max_length=200,validation_alias=AliasChoices("repository_url","repositoryUrl","RepositoryUrl"))
    installation_id: str = Field(min_length=8,max_length=256,validation_alias=AliasChoices("installation_id","installationId","InstallationId"))

class VerifyRequest(BaseModel):
    token: str = Field(min_length=20,max_length=8192,validation_alias=AliasChoices("token","Token"))
    product: Literal["doeakland","ziplang"]
    installation_id: str = Field(min_length=8,max_length=256)

@contextmanager
def _db():
    DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB_PATH,timeout=10)
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS licenses(jti TEXT PRIMARY KEY,product TEXT NOT NULL,installation_id TEXT NOT NULL,token_hash TEXT NOT NULL,issued_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,revoked INTEGER NOT NULL DEFAULT 0)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_license_install ON licenses(product,installation_id)")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def _private_key():
    encoded=os.environ.get("DOEAKLAND_ISSUER_PRIVATE_KEY","")
    if not encoded: raise RuntimeError("DOEAKLAND_ISSUER_PRIVATE_KEY is not configured")
    return serialization.load_der_private_key(base64.b64decode(encoded,validate=True),password=None)

def _public_key_b64():
    raw=_private_key().public_key().public_bytes(encoding=serialization.Encoding.Raw,format=serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")

def _b64url(raw): return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

def _decode(token):
    try:
        part,sig=token.split(".")
        payload=base64.urlsafe_b64decode(part+"="*(-len(part)%4))
        claims=json.loads(payload)
        _private_key().public_key().verify(base64.urlsafe_b64decode(sig+"="*(-len(sig)%4)),payload)
        if not isinstance(claims,dict): raise ValueError("claims must be object")
        return claims
    except Exception as exc: raise HTTPException(status_code=401,detail="Invalid signed key") from exc

def _client_ip(request):
    trusted={x.strip() for x in os.environ.get("ISSUER_TRUSTED_PROXY_IPS","").split(",") if x.strip()}
    peer=request.client.host if request.client else ""
    if peer in trusted:
        forwarded=request.headers.get("x-forwarded-for","").split(",")[0].strip()
        if forwarded: return forwarded
    return peer

def _require_admin(value):
    expected=os.environ.get("DOEAKLAND_ISSUER_ADMIN_TOKEN","")
    if not expected: raise HTTPException(status_code=503,detail="Issuer admin credential is not configured")
    if not value or not hmac.compare_digest(value,expected): raise HTTPException(status_code=401,detail="Admin authorization required")

@app.get("/health")
def health(): return {"service":"product-key-issuer","status":"ok","products":sorted(PRODUCT_REPOS)}

@app.get("/api/keys/public-key")
def public_key():
    try: return {"algorithm":"Ed25519","public_key":_public_key_b64()}
    except Exception as exc: raise HTTPException(status_code=503,detail="Issuer signing key unavailable") from exc

def _issue(body,request,admin):
    _require_admin(admin)
    expected=PRODUCT_REPOS[body.product]
    parsed=urlparse(body.repository_url.rstrip("/"))
    canonical=f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    if canonical.lower()!=expected.lower() or parsed.query or parsed.fragment:
        raise HTTPException(status_code=400,detail=f"Repository URL does not match product scope ({expected})")
    ip=_client_ip(request)
    if not ip: raise HTTPException(status_code=400,detail="Unable to determine client public IP")
    now=int(time.time()); expires=now+TOKEN_DAYS*86400; jti=str(uuid.uuid4())
    claims={"v":1,"jti":jti,"product":body.product,"repo_url":expected,"installation_id":body.installation_id,"ip":ip,"iat":now,"exp":expires}
    payload=json.dumps(claims,sort_keys=True,separators=(",",":")).encode()
    token=_b64url(payload)+"."+_b64url(_private_key().sign(payload))
    with _db() as db:
        db.execute("UPDATE licenses SET revoked=1 WHERE product=? AND installation_id=? AND revoked=0",(body.product,body.installation_id))
        db.execute("INSERT INTO licenses VALUES(?,?,?,?,?,?,0)",(jti,body.product,body.installation_id,hashlib.sha256(token.encode()).hexdigest(),now,expires))
    return {"token":token,"product":body.product,"expires_at":expires,"bound_ip":ip,"repository_url":expected,"public_key":_public_key_b64()}

@app.post("/api/keys/issue")
def issue(body:IssueRequest,request:Request,x_issuer_admin:str|None=Header(default=None)):
    return _issue(body,request,x_issuer_admin)

@app.post("/api/keys/reset")
def reset(body:IssueRequest,request:Request,x_issuer_admin:str|None=Header(default=None)):
    return _issue(body,request,x_issuer_admin)

@app.post("/api/keys/verify")
def verify(body:VerifyRequest,request:Request):
    claims=_decode(body.token); now=int(time.time())
    if claims.get("product")!=body.product: raise HTTPException(status_code=403,detail="Key is scoped to a different product")
    if claims.get("installation_id")!=body.installation_id: raise HTTPException(status_code=403,detail="Key is bound to another installation")
    if claims.get("ip")!=_client_ip(request): raise HTTPException(status_code=403,detail="Public IP changed; explicit recovery is required")
    if type(claims.get("exp")) is not int or claims["exp"]<=now: raise HTTPException(status_code=403,detail="Key expired")
    digest=hashlib.sha256(body.token.encode()).hexdigest()
    with _db() as db: row=db.execute("SELECT token_hash,revoked,expires_at FROM licenses WHERE jti=?",(claims.get("jti"),)).fetchone()
    if not row or row[1] or not hmac.compare_digest(row[0],digest) or row[2]<=now: raise HTTPException(status_code=403,detail="Key is unknown, revoked, or expired")
    return {"valid":True,"product":claims["product"],"expires_at":claims["exp"],"server_time":now,"ip":claims["ip"]}
