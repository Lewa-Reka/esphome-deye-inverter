FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends g++ git nodejs npm && rm -rf /var/lib/apt/lists/*
RUN npm install -g @anthropic-ai/claude-code@2.1.358 && pip install --no-cache-dir esphome==2026.12.2 pytest
RUN useradd --create-home agent && mkdir -p /state /job /src && chown agent /state /job /src
USER agent
COPY --chown=agent pv_inverter /src/pv_inverter
COPY --chown=agent tests /src/tests
RUN cd /src && python -m pytest -q -p no:cacheprovider tests/test_snapshot.py && rm -rf /src/pv_inverter /src/tests
RUN sed -i -E 's/^[0-9]+=/4102444800=/' ~/.platformio/.cache/http/db.data && grep -q '^4102444800=' ~/.platformio/.cache/http/db.data
ENV DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
USER root
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils squid && rm -rf /var/lib/apt/lists/*
COPY tools/ai-agent/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY tools/ai-agent/managed-settings.json /etc/claude-code/managed-settings.json
USER agent
WORKDIR /job
COPY tools/ai-agent /opt/ai-agent
COPY tools/entity_diff.py /opt/ai-agent/entity_diff.py
