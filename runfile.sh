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

if [ ! -f .env ]; then
    echo "Error: .env not found. Copy .env.example to .env and fill in real values."
    exit 1
fi

docker rm -f sophos_automation_container || true

docker build -t sophos-automation-app:latest .

docker run -d \
  --name sophos_automation_container \
  --env-file .env \
  -v "$(pwd)/certs":/app/certs:ro \
  -p 80:80 \
  -p 443:443 \
  sophos-automation-app:latest

echo "Container started."
echo "  Status:  docker exec -it sophos_automation_container supervisorctl status"
echo "  App log: docker exec -it sophos_automation_container tail -f /app/logs/app.log"
