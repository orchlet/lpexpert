# The IPsec service of this image, reached by an app that has no permission

What the image's IPsec service answers, through `/dev/binder`, to an app that has no
permission: what each call takes and what it gave, and that none of it needed a permission.
What one boot showed, on the kernel of android16-6.12-2025-09_r32, from an untrusted app with
no permission but the Internet, with the parcels made by hand (no library). What an app may
call otherwise is in "What an app may call on this image while the policy enforces, and what is
refused to it".

## What the calls gave

- `checkService("ipsec")` to the service manager (transaction 2, with the interface token
  `android.os.IServiceManager`) gives a handle (1 in that boot).
- Transaction 3 of that service (`openUdpEncapsulationSocket`) answers `status 0 resourceId 1
  port 58648 fd 4`: a socket of the app's, bound to a port; `getsockopt(IPPROTO_UDP,
  UDP_ENCAP)` on it says 2 (ESP in UDP).
- Transaction 1 (`allocateSecurityParameterIndex`), with the address `127.0.0.1` and a number
  0x11111: `status 0 resourceId 2 spi 0x11111`.
- Transaction 10 (`createTransform`), for transport mode between `127.0.0.1` and `127.0.0.1`,
  encryption `cbc(aes)` with a key of 16 bytes, authentication `hmac(sha256)` with 32 bytes,
  ESP in UDP on the encapsulation socket with the remote port 4500: `status 0 resourceId 3`.
  The configuration is read by the service with `Parcel.readTypedObject`: an int32 that says
  that the object is there (1), then its fields; only the algorithm objects nested in it are
  preceded by the name of their class (`android.net.IpSecAlgorithm`).
- Each call takes a binder object of the caller after its last argument (a plain local binder,
  followed by the int32 12), and `createTransform` a package name after it.

Nothing of this needed a permission: no refusal was logged for any of it.
