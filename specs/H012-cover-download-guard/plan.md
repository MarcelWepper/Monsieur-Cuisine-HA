# Plan H012

Factor a bytes download out of `fetch_recipe_page` (same resolver, redirect handling and size cap) and call it from `_download_cover`. Add the tests in the existing cover and recipe service test modules with a stub resolver.

Constitution check: no secrets in specs or tests (III), one spec per branch and pull request (IV), each requirement mapped to a test before it is checked (II).
