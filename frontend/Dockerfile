# Dockerfile - Multi-stage build for development and production

# Development stage
FROM node:20-alpine AS development

WORKDIR /app

# Upgrade OS packages to pick up latest security patches
RUN apk upgrade --no-cache

# Copy package files
COPY package*.json ./

# Install ALL dependencies (including devDependencies)
RUN npm ci

# Copy source files
COPY . .

# Expose Vite dev server port
EXPOSE 5173

# Start Vite dev server with HMR
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# Build stage
FROM node:20-alpine AS builder

WORKDIR /app

# Upgrade OS packages to pick up latest security patches
RUN apk upgrade --no-cache

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci

# Copy source files
COPY . .

# Build for production
RUN npm run build

# Production stage with nginx
FROM nginx:alpine AS production

# Upgrade OS packages to pick up latest security patches
RUN apk upgrade --no-cache

# Copy built files
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy nginx configuration template; the image entrypoint renders it with envsubst.
# API_UPSTREAM is the hostname of the backend service on the compose network.
ENV API_UPSTREAM=api
COPY docker/nginx.conf.template /etc/nginx/templates/default.conf.template

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]