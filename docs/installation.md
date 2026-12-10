# Installing BuildSuite Core on your own bench

On Frappe Cloud, install BuildSuite Core from the Marketplace instead.

Requirements: Frappe Framework v16 and ERPNext v16 (see the README).

```bash
# from your bench directory
bench get-app https://github.com/BuildSuite-io/buildsuite_core
bench --site <your-site> install-app buildsuite_core
bench --site <your-site> migrate
bench build
```

Then open your site and follow the setup wizard.
