# frontend/Dockerfile
# ------------------------------------------------------------
# Base Image
# ------------------------------------------------------------
FROM nginx:1.27-alpine

# ------------------------------------------------------------
# Metadata
# ------------------------------------------------------------
LABEL org.opencontainers.image.title="3D Print Detection Frontend" \
      org.opencontainers.image.description="Static HTML/CSS/JS served by NGINX" \
      org.opencontainers.image.version="1.0"

# ------------------------------------------------------------
# Copy site (HTML/CSS/JS/assets) to NGINX default web root
# ------------------------------------------------------------
COPY . /usr/share/nginx/html

# ------------------------------------------------------------
# Expose HTTP port
# ------------------------------------------------------------
EXPOSE 80

# ------------------------------------------------------------
# Run NGINX in foreground
# ------------------------------------------------------------
CMD ["nginx", "-g", "daemon off;"]
