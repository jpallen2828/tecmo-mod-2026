FROM python:3.13.0-slim
WORKDIR /srv/tecmo
COPY services/phase13/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --system --no-create-home tecmo
COPY services/__init__.py services/__init__.py
COPY services/phase13/__init__.py services/phase13/server.py services/phase13/
COPY app/phase13/__init__.py app/phase13/protocol.py app/phase13/compatibility_v3.py app/phase13/
COPY app/phase12/__init__.py app/phase12/playbooks.py app/phase12/
USER tecmo
CMD ["python", "-m", "services.phase13.server", "--render-proxy", "--v3-approved-builtins"]
