# Cloudflare Email Routing Profile Automation

This guide explains the complete process for:

- Creating the required Cloudflare API token
- Adding the token to the project
- Adding profile names to the list
- Generating profiles
- Removing profiles
- Cleaning up the local token when finished

---

## 1. Create a Cloudflare API Token

1. Log in to your Cloudflare account.
2. Open **My Profile**.
3. Go to **API Tokens**.
4. Click **Create Token**.
5. Choose **Create Custom Token**.

### Required Permissions

Add these permissions:

| Scope | Permission | Access |
|---|---|---|
| Zone | Email Routing Rules | Edit |
| Zone | Zone | Read |
| Zone | Zone Settings | Read |

Your permissions should look like this:

```text
Zone | Email Routing Rules | Edit
Zone | Zone                | Read
Zone | Zone Settings       | Read
```

### Zone Resources

Under **Zone Resources**, configure:

```text
Include
Specific zone
lumsum.shop
```

This makes the token work only with the `lumsum.shop` zone.

### Create the Token

1. Continue to the summary/review page.
2. Check the permissions and zone.
3. Click **Create Token**.
4. Copy the generated token.

> Save the token immediately. Cloudflare may not show the full token again later.

---

## 2. Create the `.env` File

In the root folder of the project, create a file named:

```text
.env
```

Add your Cloudflare token:

```env
CLOUDFLARE_API_TOKEN=YOUR_CLOUDFLARE_TOKEN_HERE
```

Example:

```env
CLOUDFLARE_API_TOKEN=abc123_your_real_token_here
```

Do not add quotes unless the project specifically requires them.

---

## 3. Make Sure `.env` Is Not Uploaded to GitHub

Your `.gitignore` file should contain:

```gitignore
.env
```

You can check it with:

```bash
git status
```

The `.env` file should not appear as a file waiting to be committed.

You can also run:

```bash
git check-ignore .env
```

---

## 4. Add Profile Names

To generate profiles, open the Python file that contains the profile-name list.

Add the names you want to create.

Example:

```python
names = [
    "john",
    "alex",
    "sam",
]
```

Only add or remove names from this list.

You do not need to change the Cloudflare logic.

For example, if you want to generate:

```text
john@lumsum.shop
alex@lumsum.shop
sam@lumsum.shop
```

your list should be:

```python
names = [
    "john",
    "alex",
    "sam",
]
```

Save the file after updating the list.

---

## 5. Generate the Profiles

Open a terminal inside the project folder.

Run the profile-generation Python file:

```bash
python <generate_file>.py
```

Replace:

```text
<generate_file>.py
```

with the actual generation script in this repository.

For example, if the file is called:

```text
generate_profiles.py
```

run:

```bash
python generate_profiles.py
```

The script will read the names from the list and create the corresponding Cloudflare Email Routing profiles/rules for:

```text
@lumsum.shop
```

---

## 6. Check the Generated Profiles

After the script finishes:

1. Open Cloudflare.
2. Select the `lumsum.shop` zone.
3. Open **Email** / **Email Routing**.
4. Open the routing rules.
5. Confirm that the new profiles/rules were created.

For example:

```text
john@lumsum.shop
alex@lumsum.shop
sam@lumsum.shop
```

---

## 7. Remove Profiles

To remove profiles, add the profile names you want to remove to the removal list used by the project.

Example:

```python
names = [
    "john",
    "sam",
]
```

Then run the removal script:

```bash
python <remove_file>.py
```

Replace:

```text
<remove_file>.py
```

with the actual removal script in this repository.

For example, if the file is:

```text
remove_profiles.py
```

run:

```bash
python remove_profiles.py
```

This would remove the configured profiles/rules for:

```text
john@lumsum.shop
sam@lumsum.shop
```

---

## 8. Verify the Profiles Were Removed

Go back to:

```text
Cloudflare
→ lumsum.shop
→ Email
→ Email Routing
→ Routing Rules
```

Confirm that the selected profiles/rules no longer exist.

---

## 9. Remove Names From the List

After generation or deletion is complete, clear the list so the same profiles are not processed accidentally the next time the script runs.

Example:

```python
names = []
```

Save the file.

---

## 10. Remove the Local Token When Finished

If you no longer need to run the project on your machine, delete the `.env` file:

### macOS / Linux

```bash
rm .env
```

### Windows PowerShell

```powershell
Remove-Item .env
```

---

## 11. Revoke the Cloudflare Token if It Is No Longer Needed

If the token was created only for this task and will not be used again:

1. Open Cloudflare.
2. Go to **My Profile**.
3. Open **API Tokens**.
4. Find the token you created for this project.
5. Revoke/delete the token.

If a token is ever accidentally pushed to GitHub, revoke it immediately and create a new token.

---

# Quick Workflow

## Create Profiles

```text
1. Create Cloudflare API token

2. Permissions:
   Zone | Email Routing Rules | Edit
   Zone | Zone                | Read
   Zone | Zone Settings       | Read

3. Zone Resources:
   Include
   Specific zone
   lumsum.shop

4. Create .env

5. Add:
   CLOUDFLARE_API_TOKEN=YOUR_TOKEN

6. Add profile names to the names list

7. Run:
   python <generate_file>.py

8. Verify profiles in Cloudflare
```

## Remove Profiles

```text
1. Add the profile names you want to remove to the removal list

2. Run:
   python <remove_file>.py

3. Verify they are removed from Cloudflare

4. Clear the names list when finished
```

---

# Important

Never put the Cloudflare API token directly inside a Python file.

Never commit this:

```text
.env
```

to GitHub.

Only the environment-variable name should be documented:

```env
CLOUDFLARE_API_TOKEN=
```

The real token must stay private.
