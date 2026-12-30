# Database backups

The database is the only record of who paid what. Have backups running, and one restore proven, before taking real money.

## Set them up in Dokploy (about 10 minutes)

1. Get a private S3 bucket at another company than the one that hosts the server (for example Cloudflare R2, Backblaze B2 or AWS S3),
   with an access key that can only reach that bucket.
2. In Dokploy: Settings, S3 Destinations. Add the bucket.
3. Open the Tap Tap PostgreSQL database, tab **Backups**, **Add backup**:
   - Destination: the bucket. Database: the name of the Tap Tap database.
   - Schedule: `0 */6 * * *` (every 6 hours, so at most 6 hours of records can be lost).
   - Prefix: `taptap`. Keep latest: `120` (30 days).
4. Press **Run now** and check that a new `.sql.gz` file is in the bucket.

Also keep `TAPPAY_SETTINGS_ENCRYPTION_KEY` somewhere safe outside the server, such as a password manager. Gateway keys saved in the admin
screen are encrypted with it and cannot be read from a backup without it.

A backup holds shop owners' emails and phone numbers: keep the bucket private.

## Prove that a backup works (once now, then every month)

On a computer with Python and the PostgreSQL tools, never against the live database:

```bash
cd backend && pip install -r requirements.txt
createdb restore_test
python3 scripts/check_backup.py ~/Downloads/<file>.sql.gz --into postgresql://localhost/restore_test
dropdb restore_test
```

It restores the file into the empty test database, brings it up to date as the API would, and checks that the ledger balances and that every
paid payment and every refund is in it once for the right amount. A backup with no payments is not called good. It refuses a database that already has tables. `The backup is good.` is the answer you want.

## When the live database is lost or damaged

1. Stop the API application in Dokploy, so nothing new is written.
2. Take one more backup of what is there, even if it looks damaged.
3. On the database's Backups tab use **Restore** with the last good file. This **replaces** what is in the database.
4. Start the API. It brings the schema up to date by itself.
5. Compare the payments since that backup with the Razorpay dashboard: payments taken after the backup are missing from Tap Tap and have to
   be looked up there.
