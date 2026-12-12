#!/usr/bin/env bash
# Control the agent on the AWS server.  Usage: ./server.sh status|trail|logs|restart|stop|start|deploy|poweroff|ssh
HOST=ubuntu@13.233.144.103
KEY=~/.ssh/tg-agent.pem
S="ssh -i $KEY -o ConnectTimeout=10 $HOST"
case "${1:-status}" in
  status)  $S 'systemctl is-active tg-agent; uptime -p; free -m | sed -n 2p; tail -5 tg-agent/logs/run.out' ;;
  trail)   $S "tail -n ${2:-40} tg-agent/logs/trail.log" ;;
  logs)    $S 'tail -f tg-agent/logs/run.out' ;;
  deploy)  # copy code (not .env/secrets) to the server and restart
           cd "$(dirname "$0")" && scp -q -i $KEY agent.py setup.py login.py requirements.txt server.sh $HOST:tg-agent/ \
             && scp -q -i $KEY tests/*.py $HOST:tg-agent/tests/ && $S 'cd tg-agent && .venv/bin/pip install -q -r requirements.txt && sudo systemctl restart tg-agent && sleep 8 && systemctl is-active tg-agent && tail -2 logs/run.out' ;;
  restart|stop|start) $S "sudo systemctl $1 tg-agent && systemctl is-active tg-agent" ;;
  poweroff) $S 'sudo systemctl poweroff' ; echo "Server powering off. Start it again in the AWS console (its IP will change: update HOST in this file)." ;;
  ssh)     $S ;;
  *) echo "usage: $0 status|trail [N]|logs|restart|stop|start|deploy|poweroff|ssh" ;;
esac
