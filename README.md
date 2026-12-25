# Groww Farm

Extract the whole folder. On Windows run Start.bat and open http://127.0.0.1:5000 in your browser. Keep the terminal open. Ctrl+C stops Flask. The first run needs Python and internet access for packages.

## Manual setup from Git Bash

Run these in the folder containing app.py.

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python app.py
```

These commands create a project environment, activate it, install Flask and start the server. Flask serves the frontend from static/. The database and local session signing key live under instance/. Both are excluded from Git. Previous browser demo profiles and jobs are separate.

## Practice

Register a test account. Choose 5 field workers for 4 hours. The estimate should be ₹2,000. Confirm and refresh My bookings. For recovery, book ploughing on 6 acres, report 2 completed and rebook the remaining 4. These are practice records using sample rates. No real suppliers are contacted.

## Admin and tests

With the virtual environment active, run `python app.py admin farmer@example.com` using the email you registered. Refresh the browser and use Admin in the footer to manage bookings. Run `python -m unittest -v` to test login, server pricing, duplicates and permissions. Open http://127.0.0.1:5000/health to check the database connection.

This package is for local development. Use a production server and deployment-specific settings before a public launch.
