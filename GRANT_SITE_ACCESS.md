# Grant read access to ONE SharePoint site (final step)

Status so far (already done): app `teso-sharepoint-sync` is registered and
`Sites.Selected` is admin-consented. The app currently gets **403** because
`Sites.Selected` grants nothing until the site is explicitly bound to the app.

This guide does the **only** remaining step: give the app **read** access to
`https://tesocorpration.sharepoint.com/sites/QualityControl`.

Run as a **tenant admin** (SharePoint admin / Global admin).

App (client) ID: `be2dd943-aafd-4bf8-8405-628ce6cc9f83`
Display name: `teso-sharepoint-sync`

---

## Option A — Graph Explorer (recommended)

### Step 1. Sign in
1. Open https://developer.microsoft.com/graph/graph-explorer
2. Top-left: **Sign in to Graph Explorer** with your **admin** account.
3. Sanity check — run this GET, you should get your profile:
   ```
   GET https://graph.microsoft.com/v1.0/me
   ```
   If you see `"Access token is empty"` → you are NOT signed in. Sign in first.

### Step 2. Consent to the permission needed to grant access
1. Click the **Modify permissions** tab (next to Request body).
2. Find and **Consent** to `Sites.FullControl.All`.
   (This is YOUR admin permission to assign access. The app stays read-only.)

### Step 3. Get the site ID
Method = **GET**, run:
```
GET https://graph.microsoft.com/v1.0/sites/tesocorpration.sharepoint.com:/sites/QualityControl
```
From the response, copy the full `id`. It looks like:
```
tesocorpration.sharepoint.com,<guid1>,<guid2>
```
Copy the WHOLE value (with the commas).

### Step 4. Grant read to the app
1. Switch the method dropdown from GET to **POST**.
2. URL (paste the id from Step 3):
   ```
   POST https://graph.microsoft.com/v1.0/sites/{SITE_ID}/permissions
   ```
3. Request body (set body type to JSON):
   ```json
   {
     "roles": ["read"],
     "grantedToIdentities": [
       {
         "application": {
           "id": "be2dd943-aafd-4bf8-8405-628ce6cc9f83",
           "displayName": "teso-sharepoint-sync"
         }
       }
     ]
   }
   ```
4. Click **Run query**. Success = **HTTP 201** and the response shows `"roles": ["read"]`.

### Step 5. Verify the grant exists
Method = **GET**:
```
GET https://graph.microsoft.com/v1.0/sites/tesocorpration.sharepoint.com:/sites/QualityControl/permissions
```
The list must contain an entry with `displayName: "teso-sharepoint-sync"` and `roles: ["read"]`.

---

## Option B — PnP PowerShell (alternative)

```powershell
Install-Module PnP.PowerShell -Scope CurrentUser   # if not installed

Connect-PnPOnline -Url "https://tesocorpration.sharepoint.com/sites/QualityControl" -Interactive

Grant-PnPAzureADAppSitePermission `
  -AppId "be2dd943-aafd-4bf8-8405-628ce6cc9f83" `
  -DisplayName "teso-sharepoint-sync" `
  -Permissions Read `
  -Site "https://tesocorpration.sharepoint.com/sites/QualityControl"
```

---

## Common mistakes (why it still returns 403)

- Method left on **GET** instead of **POST** in Step 4.
- `{SITE_ID}` is wrong — must be the full `host,guid,guid` value from Step 3.
- `Sites.FullControl.All` not consented in Step 2 → the POST itself returns 403.
- Not signed in → `"Access token is empty"`.
- Propagation: after a successful 201, allow 1–3 minutes before it works.

## Done?
After Step 4 returns **201** (and Step 5 shows the app), tell the engineer to re-run
`./verify.sh` — it should print ✅ and list the document libraries.
