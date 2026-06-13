import sys, time, secrets
sys.path.insert(0, "../backend")
from app import vault as v
t0=time.time()
mk = v._derive_mk("hunter22!!", b"\x00"*16, v._default_kdf_params())
t1=time.time()
print("mk derived in", round(t1-t0,3), "s, len=", len(mk))
dek = secrets.token_bytes(32)
edek = v._encrypt_with_key(mk, dek)
assert v._decrypt_with_key(mk, edek) == dek
pt = "sk-ABCDEFGHIJKLMNOP1234567890abcdef"
ct = v._encrypt_with_key(dek, pt.encode())
assert v._decrypt_with_key(dek, ct).decode() == pt
print("round-trip OK; ciphertext len=", len(ct))
ver = v._make_verifier(mk)
assert v._make_verifier(mk) == ver
print("verifier deterministic")
# wrong password should fail
mk2 = v._derive_mk("wrong-pw", b"\x00"*16, v._default_kdf_params())
assert v._make_verifier(mk2) != ver
print("wrong-pw rejected")