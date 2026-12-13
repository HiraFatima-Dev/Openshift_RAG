# OpenShift quick notes

OpenShift is Red Hat's Kubernetes platform. It adds developer tooling, a built-in
image registry, and stricter security defaults on top of Kubernetes.

## Source-to-Image (S2I)

An S2I build takes application source code from Git, injects it into a builder
image (for example the Python UBI image), and produces a ready-to-run container
image without writing a Dockerfile. It is useful because builds are reproducible,
developers do not need Docker, and the resulting image runs as a non-root user.

## BuildConfig and ImageStream

A BuildConfig describes how to build an image: the Git source, the strategy
(Source, Docker, or Pipeline) and where to push the output. The output goes to an
ImageStream, which tracks image tags. A Deployment can watch an ImageStream tag
and roll out automatically when a new image arrives.

## Routes

A Route exposes a Service outside the cluster with a hostname. With edge TLS
termination the OpenShift router handles HTTPS using the cluster certificate and
forwards plain HTTP to the pod. Setting the insecure policy to Redirect sends
HTTP clients to HTTPS.

## ConfigMaps and Secrets

ConfigMaps hold non-sensitive settings such as database host names. Secrets hold
credentials such as API keys and passwords. Both can be injected into pods as
environment variables.

## Persistent storage

A PersistentVolumeClaim requests durable storage. A database pod mounts the claim
so its data survives pod restarts and rescheduling.
