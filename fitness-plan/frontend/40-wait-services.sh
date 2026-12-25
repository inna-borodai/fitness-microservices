#!/bin/sh
# Повторюємо перевірку при кожному запуску, зокрема після перезапуску вузла.
set -eu
for endpoint in auth:8000/health goals:8000/ready analytics:8000/ready; do
    until wget -q -T 3 -t 1 -O /dev/null "http://$endpoint"; do
        echo "Waiting for $endpoint"
        sleep 2
    done
done
