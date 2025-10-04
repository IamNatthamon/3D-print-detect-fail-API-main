# frontend/static/assets/Dockerfile
# ------------------------------------------------------------
# Base Image
# ------------------------------------------------------------
FROM nginx:1.27-alpine

# ------------------------------------------------------------
# Environment & Metadata
# ------------------------------------------------------------
LABEL maintainer="Your Name <your.email@example.com>" \
      description="Static frontend for 3D Print Detection project" \
      version="1.0"

# ------------------------------------------------------------
# Copy frontend build (HTML, CSS, JS, assets) to NGINX default web root
# ------------------------------------------------------------
COPY . /usr/share/nginx/html

# ------------------------------------------------------------
# Expose HTTP port
# ------------------------------------------------------------
EXPOSE 80

# ------------------------------------------------------------
# Healthcheck (optional)
# ------------------------------------------------------------
# HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://localhost:80/ || exit 1

# ------------------------------------------------------------
# Run nginx
# ------------------------------------------------------------
CMD ["nginx", "-g", "daemon off;"]
