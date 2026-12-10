from getpass import getpass
from backend.config.settings import get_settings
from backend.database.connection import get_supabase_client

token = "eyJhbGciOiJFUzI1NiIsImtpZCI6IjdkZTI4Njk2LTc5YjktNGVjMi04ZjgxLWE0OGMyYTRhNzExNSIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJodHRwczovL2plb3doc3ZuaGxhcmdtbmhraHVjLnN1cGFiYXNlLmNvL2F1dGgvdjEiLCJzdWIiOiJiYzEyYTcwNy03YWFlLTRmOGMtODA4NC03ZGU0ZjJiMTQ0YzEiLCJhdWQiOiJhdXRoZW50aWNhdGVkIiwiZXhwIjoxNzk2MjE3Mzg2LCJpYXQiOjE3OTYyMTM3ODYsImVtYWlsIjoiYXNoYXJ1bGxhaC5raGFuMjQ2OEBnbWFpbC5jb20iLCJwaG9uZSI6IiIsImFwcF9tZXRhZGF0YSI6eyJwcm92aWRlciI6ImVtYWlsIiwicHJvdmlkZXJzIjpbImVtYWlsIl19LCJ1c2VyX21ldGFkYXRhIjp7ImVtYWlsIjoiYXNoYXJ1bGxhaC5raGFuMjQ2OEBnbWFpbC5jb20iLCJlbWFpbF92ZXJpZmllZCI6dHJ1ZSwib3JnYW5pemF0aW9uX25hbWUiOiJQZXJzb25hbCBPcmdhbml6YXRpb24iLCJwaG9uZV92ZXJpZmllZCI6ZmFsc2UsInN1YiI6ImJjMTJhNzA3LTdhYWUtNGY4Yy04MDg0LTdkZTRmMmIxNDRjMSJ9LCJyb2xlIjoiYXV0aGVudGljYXRlZCIsImFhbCI6ImFhbDEiLCJhbXIiOlt7Im1ldGhvZCI6InBhc3N3b3JkIiwidGltZXN0YW1wIjoxNzk2MjEzNzg2fV0sInNlc3Npb25faWQiOiJjM2U3Y2E3Yy00NmM5LTQxZGEtOTMxNy0zMWE1MjNlMTI3ZTAiLCJpc19hbm9ueW1vdXMiOmZhbHNlfQ.Cy4E2mpPVFsJlA-_NVd3VLQV2vUQqE5P-zPp7WOnjT1gm7BEyskldrqrCShkLGwNpeL3ZSDVPo69kd3Ha-sZfg"
client = get_supabase_client(get_settings())

try:
    response = client.auth.get_claims(token)
    print("Verification: SUCCESS")
    print("Response type:", type(response).__name__)

    if isinstance(response, dict):
     print("Response keys:", list(response.keys()))

    for key, value in response.items():
        print(f"{key} type:", type(value).__name__)
        if isinstance(value, dict):
            print(f"{key} keys:", list(value.keys()))

except Exception as exc:
    print("Verification: FAILED")
    print("Exception:", type(exc).__name__)
    print("Error:", str(exc))
