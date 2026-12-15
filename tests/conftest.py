"""Test configuration.

Settings have required values with no defaults, so supply dummy ones before
any `app` module is imported. Real environment variables still win.
"""

import os

TEST_ENV = {
    "SUPABASE_URL": "https://test-project.supabase.co",
    "SUPABASE_ANON_KEY": "test-anon-key",
    "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
    "DB_HOST": "localhost",
    "DB_USER": "postgres",
    "DB_PASSWORD": "test-password",
    "PAYMENT_WEBHOOK_SECRET": "test-webhook-secret",
}

for key, value in TEST_ENV.items():
    os.environ.setdefault(key, value)
