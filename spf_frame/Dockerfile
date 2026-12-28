ARG BUILD_FROM=ghcr.io/home-assistant/aarch64-base-python:3.13-alpine3.24
FROM $BUILD_FROM

RUN apk add --no-cache libusb font-dejavu tzdata

RUN pip3 install --no-cache-dir --root-user-action=ignore pyusb==1.3.1 pillow websocket-client

# Ícones (Material Design Icons, os mesmos do HA)
ADD https://cdn.jsdelivr.net/npm/@mdi/font@7.4.47/fonts/materialdesignicons-webfont.ttf /app/mdi.ttf
# nomes dos ícones ("mdi:coffee" → código), para os avisos e a faixa de informações
ADD https://cdn.jsdelivr.net/npm/@mdi/font@7.4.47/css/materialdesignicons.css /app/mdi.css

COPY render.py spf_frame.py radar.py tablet.py editor.html tablet.html teste.html acordado.mp4 versiculos.json /app/

# Sem o /init do s6: ele limpa o ambiente e o SUPERVISOR_TOKEN/TZ não chegam
# ao Python. Processo único, não precisa de supervisor de serviços.
ENV PYTHONIOENCODING=utf-8
ENTRYPOINT []
CMD ["python3", "-u", "/app/spf_frame.py"]
