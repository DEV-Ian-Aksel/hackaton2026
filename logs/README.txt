SafeRise writes application errors to saferise.log in this folder after the app starts.
The file rotates at 2 MB and keeps up to three older files.
Entries contain a request reference, endpoint, HTTP status, and Supabase error code.
Passwords, access tokens, form contents, and request bodies are not logged.
