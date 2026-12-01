# Barangay Management System (Python + Flask)

## Included features
- Admin/staff login
- Dashboard with resident, document request, and pending complaint counts
- Resident records: add, search, edit, delete
- Document requests: create and update status (Pending, Processing, Approved, Released, Rejected)
- Complaints and reports: file, update status, record action taken
- Change password
- SQLite database is created automatically

## Requirements
- Python 3.10 or newer
- Internet connection only if you want the optional Google Fonts styling; the system itself runs locally.

## Windows installation
1. Extract `Barangay_Management_System.zip`.
2. Open the extracted folder in File Explorer.
3. Click the address bar, type `powershell`, and press Enter.
4. Run:
   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   py -m pip install -r requirements.txt
   py app.py
   ```
5. Open http://127.0.0.1:5000 in your browser.

If PowerShell blocks activation, run this for the current terminal:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

## Default login
- Username: `admin`
- Password: `admin123`

Change the default password immediately using **Account Settings**.

## Important before real barangay deployment
This is a starter/demo system. Before using real resident records, configure a strong secret key, use HTTPS and secure hosting, add role-based permissions and audit logs, set up encrypted backups, and have the barangay's privacy officer review the collection, access, retention, and disclosure of personal information under the Data Privacy Act. Do not expose the development server publicly.


## Approved document PDF generation
After a document request is marked **Approved** or **Released**, the request list displays a **Generate PDF** link. It opens a printable certificate draft in a new browser tab. Complete the barangay name/details and verify the contents; an authorized official must sign it before official release. Install the added PDF dependency by running `py -m pip install -r requirements.txt`.
