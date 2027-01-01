# Local database (Windows)

PostgreSQL 17.12 with PostGIS 3.7.0, unpacked from the official binary archives into
`%LOCALAPPDATA%\ReliefOps` (outside OneDrive). No admin rights, no Windows service.

| Item | Value |
|---|---|
| Address | `localhost:5432`, this machine only |
| Databases | `reliefops`, `reliefops_test`, both with `postgis` and `pg_trgm` |
| Application role | `reliefops` (not a superuser; owns both databases) |
| Passwords | `%APPDATA%\postgresql\pgpass.conf`, outside the repository |
| Connection URL | `postgresql+psycopg://reliefops@localhost:5432/reliefops` |
| Log | `%LOCALAPPDATA%\ReliefOps\postgres.log` |

The database does not start with Windows. From the repository root:

```
.\scripts\db.ps1 start
.\scripts\db.ps1 status
.\scripts\db.ps1 stop
```

If PowerShell blocks the script, run it as
`powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start`.

## Setting up again

1. Download `postgresql-17.x-windows-x64-binaries.zip` (EnterpriseDB) and
   `postgis-bundle-pg17-*x64.zip` (download.osgeo.org/postgis/windows).
2. Unpack PostgreSQL into `%LOCALAPPDATA%\ReliefOps`, then copy the PostGIS folders over `pgsql`.
3. **Restore PostgreSQL's own `bin\libcurl.dll`.** The PostGIS archive overwrites it with a
   build that needs libraries it does not ship, and `CREATE EXTENSION postgis` then fails.
4. `initdb` with `--auth=scram-sha-256 --encoding=UTF8`, create the role and databases, and
   create both extensions in each database as `postgres`.
