FROM docker.io/madebytimo/python AS python-packages

COPY requirements.txt /root/builder/requirements.txt
WORKDIR /root/builder
RUN pip3-latest install --prefix /root/builder/python-packages -r requirements.txt

FROM docker.io/madebytimo/python

RUN apt update -qq && apt install -y -qq --no-install-recommends \
        libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-render-util0 libxcb-util1 libxcb-xkb1 libxkbcommon-x11-0 \
        libxcb-randr0 libxcb-sync1 libxcb-xfixes0 libxcb-shape0 \
        libx11-6 libx11-xcb1 libgl1 libegl1 \
        libglib2.0-0t64 libfontconfig1 libfreetype6 libdbus-1-3 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=python-packages /root/builder/python-packages /usr/local

WORKDIR /opt/simcirc
COPY simcirc.py simcirc_core.py simcirc_ui.py requirements.txt ./
COPY examples ./examples
COPY tests ./tests

ENV HOME=/media/user \
    PYTHONDONTWRITEBYTECODE=1

USER user
ENTRYPOINT ["python3", "/opt/simcirc/simcirc.py"]
CMD ["--circuit", "examples/led.yaml"]

LABEL org.opencontainers.image.source="https://github.com/madebyTimo/simulation-software-engineering-review-exercise"
