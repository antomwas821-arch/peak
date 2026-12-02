# SunPeak Solar Solutions — Full-stack web application

This project keeps the original SunPeak Solar website and adds a Flask backend, SQLite database, customer portal and administrator dashboard.

## Features

- Existing public-facing website and responsive layout retained.
- Live solar product catalogue loaded from the database.
- Customer registration, login and logout.
- Passwords stored as secure password hashes (never as plain text).
- Customer portal for viewing account enquiries and sending support messages.
- Contact form and free consultation requests saved to the database.
- Newsletter subscriptions saved to the database.
- Admin dashboard with overview counts, enquiry status management, consultation requests, customer list, product management and customer support replies.
- Session cookies marked HttpOnly and SameSite=Lax; write API requests use a CSRF token.

## Requirements

- Python 3.10 or newer
- pip

## Run on Windows

1. Extract the ZIP file.
2. Open the `Solar` folder in VS Code.
3. Open a terminal in that folder.
4. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

5. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

6. Copy `.env.example` to `.env` and set a long random `SECRET_KEY`. The application reads environment variables automatically when launched through the included `run_windows.bat`; alternatively set them in your terminal.
7. Create the first administrator account:

   ```powershell
   $env:SECRET_KEY = "put-a-long-random-secret-here"
   flask --app app create-admin
   ```

   Enter the administrator name, email and a password of at least 12 characters when prompted. Do not share these credentials.

8. Start the server:

   ```powershell
   python app.py
   ```

9. Open these addresses in your browser:
   - Website: http://127.0.0.1:5000/
   - Customer portal: http://127.0.0.1:5000/portal
   - Admin dashboard: http://127.0.0.1:5000/admin

## Windows quick start

You can also run `run_windows.bat` after installing the requirements and setting the secret key. It starts the development server on your computer.

## Database

SQLite database is created automatically at `instance/sunpeak.db`. The original eight solar packages are inserted on first launch. Back up this file regularly. To use PostgreSQL for a public production deployment, replace the SQLite data layer with a PostgreSQL driver and set a persistent database connection.

## Before public deployment

This ZIP is a runnable local application, not a deployed public website. Before production use:

- Set a unique, high-entropy `SECRET_KEY` and `COOKIE_SECURE=1` behind HTTPS.
- Use a production WSGI server such as Waitress (Windows) or Gunicorn (Linux), not Flask's development server.
- Use a persistent database and configure backups.
- Configure HTTPS, domain/DNS, monitoring, email delivery and a production hosting provider.
- Review privacy notices, retention policy and applicable Kenyan data-protection obligations.
- Add operational controls such as login rate limiting, password reset and verified email before accepting public customer accounts at scale.

## Notes

- WhatsApp remains an optional direct-contact path. Contact form, consultation and newsletter submissions now save to the site's own database; they no longer rely on opening Gmail or a third-party form endpoint.
- Admin accounts are created only through the Flask CLI command. Public registration always creates a customer role.
- The customer portal associates enquiries with a signed-in account when the customer is logged in at submission time. Guest enquiries remain available to administrators.
