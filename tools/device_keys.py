"""One-time offline pairing of the owner's installations. No network or key logging."""
import argparse
from base64 import b64decode, b64encode
import json
from functools import lru_cache
import os
from pathlib import Path
from tools import key_vault as vault


def location():
    return vault.PRIVATE.parent / 'device-private.pem'


def create(path, data):
    if path.resolve().is_relative_to(vault.ROOT):
        raise ValueError('PRIVATE_LOCATION')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(data)


def request():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import rsa
    path=location()
    if not path.exists():
        key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        create(path,key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption()))
    key=ser.load_pem_private_key(vault.private_bytes(path),None)
    public=key.public_key().public_bytes(ser.Encoding.PEM,ser.PublicFormat.SubjectPublicKeyInfo)
    out=path.with_name('CMISS-public.txt')
    if not out.exists():
        create(out,public)
    if out.read_bytes()!=public:
        raise ValueError('PUBLIC_MISMATCH')
    return out


def padding():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.padding import OAEP,MGF1
    return OAEP(mgf=MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=b'CMISS-device-v1')


def package(public, values):
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.fernet import Fernet
    from tools.api_keys import NAMES,status
    target=ser.load_pem_public_key(public)
    if (not isinstance(target,rsa.RSAPublicKey) or target.key_size!=3072 or
            target.public_numbers().e!=65537 or set(values)!=set(NAMES) or
            any(status(k,values)!='PRESENT' for k in NAMES)):
        raise ValueError('INVALID_SOURCE')
    key=Fernet.generate_key()
    token=Fernet(key).encrypt(json.dumps(dict(schema='cmiss-providers-v1',keys=values)).encode())
    vault.decode(token,key,NAMES)
    return json.dumps(dict(wrapped=b64encode(target.encrypt(key,padding())).decode(),
                           token=token.decode())).encode()


def unpack(data,names):
    return dict(_unpack(data,tuple(names),vault.private_bytes(location())))


@lru_cache(maxsize=1)
def _unpack(data,names,pem):
    from cryptography.hazmat.primitives import serialization as ser
    obj=json.loads(data)
    private=ser.load_pem_private_key(pem,None)
    key=private.decrypt(b64decode(obj['wrapped'],validate=True),padding())
    return vault.decode(obj['token'].encode(),key,names)


def installed():
    return location().with_name('device-bundle.json')


def install(data):
    from tools.api_keys import NAMES
    if len(data)>65536:
        raise ValueError('SIZE')
    unpack(data,NAMES)
    if not installed().exists():
        create(installed(),data)
    if vault.private_bytes(installed())!=data.strip():
        raise ValueError('EXISTING_DEVICE_BUNDLE')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--request',action='store_true')
    group.add_argument('--install',type=Path)
    group.add_argument('--pack',type=Path)
    args=parser.parse_args()
    try:
        if args.request:
            print(request())
        elif args.install:
            install(args.install.read_bytes())
            print('DEVICE_INSTALLED')
        else:
            from tools.api_keys import values
            out=args.pack.with_name('CMISS-device.json')
            create(out,package(args.pack.read_bytes(),values()))
            print(out)
    except ImportError:
        parser.exit(1,'INSTALL_CRYPTOGRAPHY\n')
    except FileExistsError:
        parser.exit(1,'EXISTING_FILE_PRESERVED\n')
    except Exception:
        parser.exit(1,'DEVICE_OPERATION_FAILED\n')


if __name__=='__main__':
    main()
