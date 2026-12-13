# PostgreSQL 16 + pgvector, based on the Red Hat/sclorg image so it runs under
# OpenShift's default "restricted" SCC (random UID) without extra privileges.
FROM quay.io/sclorg/postgresql-16-c9s:latest

USER 0
ARG PGVECTOR_VERSION=v0.8.0
RUN dnf install -y --setopt=install_weak_deps=False \
        gcc make git redhat-rpm-config postgresql-server-devel \
 && git clone --branch ${PGVECTOR_VERSION} --depth 1 https://github.com/pgvector/pgvector.git /tmp/pgvector \
 && cd /tmp/pgvector \
 && make OPTFLAGS="" \
 && make install \
 && cd / && rm -rf /tmp/pgvector \
 && dnf clean all
USER 26
