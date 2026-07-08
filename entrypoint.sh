#!/bin/bash
# Copyright 2026 Maziyar Hamzavi # 
# Licensed under the Apache License, Version 2.0 (the "License"); 
# you may not use this file except in compliance with the License. 
# You may obtain a copy of the License at 
# 
# https://www.apache.org/licenses/LICENSE-2.0 # 
# Unless required by applicable law or agreed to in writing, software 
# distributed under the License is distributed on an "AS IS" BASIS, 
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. 
# See the License for the specific language governing permissions and 
# limitations under the License.

set -e

if [ ! -f /etc/supervisor/conf.d/supervisord.conf ]; then
    echo "Error: /etc/supervisor/conf.d/supervisord.conf not found!"
    exit 1
fi

# Generate a self-signed cert only if the mounted volume didn't provide one.
if [ ! -f /app/certs/certificate.crt ] || [ ! -f /app/certs/privatekey.key ]; then
    echo "No cert found in /app/certs — generating self-signed fallback."
    mkdir -p /app/certs
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout /app/certs/privatekey.key \
        -out /app/certs/certificate.crt \
        -subj "/CN=localhost"
fi

mkdir -p /app/logs
touch /app/logs/flask_err.log /app/logs/flask_out.log /app/logs/nginx_err.log /app/logs/nginx_out.log
chmod 664 /app/logs/*.log

echo "Starting Supervisord..."
exec /usr/bin/supervisord -c /etc/supervisor/conf.d/supervisord.conf
