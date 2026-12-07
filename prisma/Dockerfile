FROM node:22-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit && chown -R node /srv
COPY --chown=node . .
USER node
CMD ["npx", "prisma", "migrate", "deploy"]
