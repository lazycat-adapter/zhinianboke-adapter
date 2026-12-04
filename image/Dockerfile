FROM registry.lazycat.cloud/peter/playwright/python@sha256:8542d044064475043d7628c1cca0f066311c84cab0a508945109c7447d7c2392
COPY python/ /opt/zhinianboke/python/
ENV PYTHONPATH=/opt/zhinianboke/python
RUN python3 -c 'import asyncmy, cv2, numpy, playwright, uvloop; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); p.stop()'
