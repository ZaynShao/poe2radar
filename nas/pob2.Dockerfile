# pob2(pob4agents)运行时:ubuntu 24.04 + pob2 需要的 libatomic1。pob2 本体以只读方式挂载,不打进镜像。
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
