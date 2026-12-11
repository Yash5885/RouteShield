FROM node:22-bookworm-slim
WORKDIR /app/frontend
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
USER node
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
