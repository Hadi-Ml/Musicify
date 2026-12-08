FROM node:22-alpine

WORKDIR /workspace/frontend

# Install dependencies first so the layer is cached.
COPY package.json package-lock.json* ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
