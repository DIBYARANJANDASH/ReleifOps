# ReliefOps web app

Sign-in, Overview, report form, Incident Desk with map, incident detail, Verification Workspace,
Resource Center, Allocation Planning, Situation Reports and Administration.

Start the database, API and worker first (see `../backend/README.md`). Then, from this folder.
In PowerShell use `npm.cmd` if `npm` is blocked by the execution policy.

```
npm install
npm run dev      # http://localhost:5173
npm test         # component tests
npm run e2e      # browser test in Edge; empties the reliefops_test database
npm run build    # type check and production build
```

For accounts and sample reports, run once from `../backend`:
`python -m app.cli seed-demo` (you choose the password), then run the worker.

Map tiles come from `tile.openstreetmap.org`, which therefore sees which areas you view. Set
`VITE_TILE_URL` to use another provider. OpenStreetMap's public tiles are not meant for heavy use.

`src/api/types.ts` mirrors `backend/app/schemas` by hand; change both together.
