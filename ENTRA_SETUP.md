# Entra ID setup — read-only, single-site access (least privilege)

Goal: give an app (used by Airbyte / the ingestor) **read-only, app-only** access to
**only** this site:

```
https://tesocorpration.sharepoint.com/sites/QualityControl
```

We use **`Sites.Selected`** (NOT `Sites.Read.All`). `Sites.Selected` grants nothing by
itself — access is then explicitly granted to one specific site, with the `read` role.

---

## Part 1 — Create the app registration
*(role required: Application Developer or higher)*

1. **Entra ID → App registrations → New registration.**
2. Name: `teso-sharepoint-sync`. Supported account types: **Single tenant**. Leave Redirect URI empty. **Register.**
3. On **Overview**, copy:
   - **Application (client) ID**
   - **Directory (tenant) ID**
4. **Certificates & secrets → New client secret** → copy the secret **Value** (shown once).

## Part 2 — Add the API permission
*(consent step needs a Global Administrator / Privileged Role Administrator)*

1. **API permissions → Add a permission → Microsoft Graph → Application permissions.**
2. Search and add: **`Sites.Selected`**.
3. Click **Grant admin consent for <tenant>**. Status must turn green ✅.
   (Do NOT add `Sites.Read.All` / `Files.Read.All` — those are tenant-wide.)

## Part 3 — Grant READ to ONLY the QualityControl site
*(run by an admin with SharePoint admin / site full control)*

`Sites.Selected` is inert until you bind the app to a specific site with a role.
Pick one option.

### Option A — PnP PowerShell (recommended)

```powershell
Install-Module PnP.PowerShell -Scope CurrentUser   # once

Connect-PnPOnline -Url "https://tesocorpration.sharepoint.com/sites/QualityControl" -Interactive

Grant-PnPAzureADAppSitePermission `
  -AppId "<APPLICATION_CLIENT_ID>" `
  -DisplayName "teso-sharepoint-sync" `
  -Site "https://tesocorpration.sharepoint.com/sites/QualityControl" `
  -Permissions Read
```

### Option B — Microsoft Graph (Graph Explorer or curl)

1. Get the **site id**:

```http
GET https://graph.microsoft.com/v1.0/sites/tesocorpration.sharepoint.com:/sites/QualityControl
```

Copy the `id` from the response (format: `host,siteCollectionId,siteId`).

2. Grant the **read** role to the app on that site:

```http
POST https://graph.microsoft.com/v1.0/sites/{SITE_ID}/permissions
Content-Type: application/json

{
  "roles": ["read"],
  "grantedToIdentities": [
    { "application": { "id": "<APPLICATION_CLIENT_ID>", "displayName": "teso-sharepoint-sync" } }
  ]
}
```

> The account doing this POST needs `Sites.FullControl.All` (admin). The app itself stays read-only.

---

## Values to hand back (for Airbyte / .env)

| Name | From |
|---|---|
| Tenant ID | Part 1, step 3 |
| Client ID | Part 1, step 3 |
| Client secret | Part 1, step 4 |
| Site URL | `https://tesocorpration.sharepoint.com/sites/QualityControl` |

## Verify

Acquire a token (client credentials) and call:

```http
GET https://graph.microsoft.com/v1.0/sites/tesocorpration.sharepoint.com:/sites/QualityControl/drives
```

- 200 + list of document libraries → success (read-only, this site only).
- 403 → site permission grant (Part 3) is missing or not applied yet.

## Summary (what to tell the admin)

1. Register app, create client secret.
2. Add Graph application permission **`Sites.Selected`** and **grant admin consent**.
3. Grant the app the **`read`** role on **only** the `QualityControl` site (PnP or Graph).

No tenant-wide access is given. The app can read just this one site, nothing else.
