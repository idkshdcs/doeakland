import base64, os, tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
import issuer.app as mod

class IssuerTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  os.environ["DOEAKLAND_ISSUER_ADMIN_TOKEN"]="test-admin-secret"
  key=Ed25519PrivateKey.generate()
  der=key.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
  os.environ["DOEAKLAND_ISSUER_PRIVATE_KEY"]=base64.b64encode(der).decode()
  self.old=mod.DB_PATH; mod.DB_PATH=Path(self.tmp.name)/"issuer.sqlite3"
  self.client=TestClient(mod.app,client=("198.51.100.10",12345))
 def tearDown(self):
  mod.DB_PATH=self.old; self.tmp.cleanup()
  os.environ.pop("DOEAKLAND_ISSUER_ADMIN_TOKEN",None); os.environ.pop("DOEAKLAND_ISSUER_PRIVATE_KEY",None)
 def payload(self,product="doeakland"):
  return {"product":product,"repository_url":f"https://github.com/idkshdcs/{product}","installation_id":"machine-identifier"}
 def test_issue_and_verify(self):
  r=self.client.post("/api/keys/issue",json=self.payload(),headers={"X-Issuer-Admin":"test-admin-secret"})
  self.assertEqual(r.status_code,200,r.text)
  v=self.client.post("/api/keys/verify",json={"token":r.json()["token"],"product":"doeakland","installation_id":"machine-identifier"})
  self.assertEqual(v.status_code,200,v.text)
 def test_wrong_repository_rejected(self):
  p=self.payload(); p["repository_url"]="https://github.com/idkshdcs/ziplang"
  r=self.client.post("/api/keys/issue",json=p,headers={"X-Issuer-Admin":"test-admin-secret"})
  self.assertEqual(r.status_code,400)
 def test_issue_requires_admin(self):
  r=self.client.post("/api/keys/issue",json=self.payload("ziplang"))
  self.assertEqual(r.status_code,401)
