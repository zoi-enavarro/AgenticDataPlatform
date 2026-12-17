"""Agent Gateway Root CA Trust Initializer.

Bakes and injects the Agent Gateway TLS Inspection CA into the runtime
CA trust store (OpenSSL, gRPC, requests, httpx, certifi, aiohttp).
"""

from __future__ import annotations

import os
from pathlib import Path
import ssl

# Agent Gateway TLS Inspection Root CAs for europe-west1
AGENT_GATEWAY_ROOT_CERTS = [
    # ssg-agent-gateway-dev
    """-----BEGIN CERTIFICATE-----
MIIDxTCCAq2gAwIBAgITJO4kLTaivbp5PsCa0vhPH/pSCzANBgkqhkiG9w0BAQsF
ADBgMSUwIwYDVQQKExxHb29nbGUgQ2xvdWQgTWFuYWdlZCBTZXJ2aWNlMTcwNQYD
VQQDEy5BZ2VudCBHYXRld2F5IFRMUyBJbnNwZWN0aW9uIENBIChldXJvcGUtd2Vz
dDEpMB4XDTI2MTAwNDEwNTEyNloXDTM2MTAwMTEwNTEyNVowYDElMCMGA1UEChMc
R29vZ2xlIENsb3VkIE1hbmFnZWQgU2VydmljZTE3MDUGA1UEAxMuQWdlbnQgR2F0
ZXdheSBUTFMgSW5zcGVjdGlvbiBDQSAoZXVyb3BlLXdlc3QxKTCCASIwDQYJKoZI
hvcNAQEBBQADggEPADCCAQoCggEBAIqOtX8sTARd30ZWl8jx6AaIY9a8JTkyHGOZ
AWiaUhDU+ML4cATgHzlWsOdcmoYtsEXIhffEb5eo9VmIoa/CB16Vmt9pqr3tElRo
eht8kY1saHVSxe+WaonqvrVFPLPONILkOLnz1vHQLRKT2sz7PzFBI+nzlMgJbqOr
EEGwzEd9XNk8qN2RG4QtJkf4lWDJhXrAv3Zo9hzkTZn9gnDUQqNQPyGt4iT6ge5Y
exX1HMOYBgEvvbnVxEojpA+CNaEjKh4pvdTWSu3BwATN16gCa/C+bOcF29TleSQw
8/NswN/SfQSyUEC+FjpzVR8cylD8QjuX0XBDCDIZSU3WQOY/EoUCAwEAAaN4MHYw
DgYDVR0PAQH/BAQDAgEmMBMGA1UdJQQMMAoGCCsGAQUFBwMBMA8GA1UdEwEB/wQF
MAMBAf8wHQYDVR0OBBYEFHQjk1f6x4E8mdM1mzecPGmqUzbTMB8GA1UdIwQYMBaA
FHQjk1f6x4E8mdM1mzecPGmqUzbTMA0GCSqGSIb3DQEBCwUAA4IBAQBP1dQeL3f0
yLVs4iVMB5Mbc9cuT2RPu1FdSpo2Pjl0WSOgUuPxM3sUsPz9Oj9jhnd6NxPqK6vR
H4fCecTpnsOXGGVsqwIBz7m58zJIH8kST3nZ5Vzkt3rqCn0RG2RbPQWS9ojOfdya
LqLeyq+q7bKuSjt+IjVunb43Q5eBbSRITDxcdhfemsv8PFgEimQWohjNM3FAW8KG
I8d9YfDKotlLvVHrU38mQloh6QMYJV8KOn0acBcu/kT92LIHudjnek4bWWjBmrkl
um6zpusc8rx3nqjlxdXETes3U3Lt1KgqZpFAV7WwbdouIbbuJMYpXRhJHD8md0mR
5WXEXXsex9YZ
-----END CERTIFICATE-----""",
    # ssg-agent-gateway-prod
    """-----BEGIN CERTIFICATE-----
MIIDxjCCAq6gAwIBAgIUAMjoXv1Rhf+iw8QgQszSKB8nGykwDQYJKoZIhvcNAQEL
BQAwYDElMCMGA1UEChMcR29vZ2xlIENsb3VkIE1hbmFnZWQgU2VydmljZTE3MDUG
A1UEAxMuQWdlbnQgR2F0ZXdheSBUTFMgSW5zcGVjdGlvbiBDQSAoZXVyb3BlLXdl
c3QxKTAeFw0yNjA5MjgxMjUwNTdaFw0zNjA5MjUxMjUwNTZaMGAxJTAjBgNVBAoT
HEdvb2dsZSBDbG91ZCBNYW5hZ2VkIFNlcnZpY2UxNzA1BgNVBAMTLkFnZW50IEdh
dGV3YXkgVExTIEluc3BlY3Rpb24gQ0EgKGV1cm9wZS13ZXN0MSkwggEiMA0GCSqG
SIb3DQEBAQUAA4IBDwAwggEKAoIBAQCv24246Z2MKLBY9frDoZQoZU0deJFBC+w3
ZaI8mwzoCTaHihD2rT2eQsFmNYj0HRsqcc/K6SsO4vgw0k5XIWLDdc3ChTSV6MLq
5g+LqpcEjLvV1U4WfWlRUHiCNhWoMlgzIvvHBFxek6kpwv8te/7B4bP9x7zKSXiW
l7MGoLQdwXae91n4HbvgRQm5GlFv5yZgZuWgIh+pIoe/6prypKZTLLcCHEVQgOKg
HZb4nWU1jdTjq8TgWLiXF3Y4SjO99Rdz1JctJMQ1ZWNj55AkbjwpY4KBbZ6cdpvC
x45Peb5o8efis7kqt9uonrx0TO9bs3RGyBTuDx0HUsiWFf2s8XxlAgMBAAGjeDB2
MA4GA1UdDwEB/wQEAwIBJjATBgNVHSUEDDAKBggrBgEFBQcDATAPBgNVHRMBAf8E
BTADAQH/MB0GA1UdDgQWBBQX+JTmyp3ybIAmIIKHO5ksBGsZxzAfBgNVHSMEGDAW
gBQX+JTmyp3ybIAmIIKHO5ksBGsZxzANBgkqhkiG9w0BAQsFAAOCAQEAMoqJ7AEV
pfFuMN8aaA/v1e1RvkAXVIcXUIZlJIcBz6A92gPUUBwcpIs2EMoIVruEJbsek/OY
EU3kr6/t25HeEZphupB+1hlI2vIOUNkn9UIOi6m2GhLaoaZwE5NPoTLAhPQj4EkV
NPUA1uZIrFx+ZWn+olzzNuj2lrtLLZCSgNMxEvD7p9CX3O8Zwa/QtWpbOOG9P9XY
pnbgy6M/Xso+KEYuta06SAIuoWLUgeHmFz4V055UJyDHJSGOf9Vhtp5Db9bQLYlX
S9e+lHDZRDo04uNOTsNk9DwxZzXNQw1my506ODQnLTRjyaaW6EILvax52bAOVv5/
F4GLb+9sLrzd1A==
-----END CERTIFICATE-----""",
]


def setup_agent_gateway_ca() -> str:
    """Configures the combined CA bundle trusting the Agent Gateway."""
    combined_path = Path("/tmp/combined_ca.pem")
    try:
        import certifi

        base_bundle = certifi.where()
    except Exception:
        base_bundle = "/etc/ssl/certs/ca-certificates.crt"

    bundle_content = ""
    if os.path.exists(base_bundle):
        try:
            with open(base_bundle, "r", encoding="utf-8") as f:
                bundle_content = f.read()
        except Exception:
            pass

    for cert in AGENT_GATEWAY_ROOT_CERTS:
        if cert.strip() not in bundle_content:
            bundle_content = bundle_content + "\n" + cert.strip() + "\n"

    try:
        combined_path.write_text(bundle_content, encoding="utf-8")
        ca_file = str(combined_path)
    except Exception:
        return base_bundle

    os.environ["REQUESTS_CA_BUNDLE"] = ca_file
    os.environ["SSL_CERT_FILE"] = ca_file
    os.environ["GRPC_DEFAULT_SSL_ROOTS_FILE_PATH"] = ca_file

    try:
        import certifi

        certifi.where = lambda: ca_file
    except Exception:
        pass

    try:
        _orig_create_default_context = ssl.create_default_context

        def _custom_create_default_context(
            purpose=ssl.Purpose.SERVER_AUTH,
            *,
            cafile=None,
            capath=None,
            cadata=None,
        ):
            if cafile is None and cadata is None:
                cafile = ca_file
            return _orig_create_default_context(
                purpose=purpose, cafile=cafile, capath=capath, cadata=cadata
            )

        ssl.create_default_context = _custom_create_default_context
        ssl._create_default_https_context = _custom_create_default_context
    except Exception:
        pass

    return ca_file


if os.environ.get("ENABLE_AGENT_GATEWAY_TLS", "false").lower() in ("true", "1", "yes"):
    setup_agent_gateway_ca()

