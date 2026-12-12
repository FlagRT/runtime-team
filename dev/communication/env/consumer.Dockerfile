# Thin consumer of an already verified image from dev/images/RELEASE_INDEX.yaml.
# Supply its local ref explicitly, after checking docker image inspect against
# the release index. Do not pull or rebuild the shared base on a test server.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
LABEL org.flagrt.purpose="isolated multi-card training consumer"
ENV PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1
