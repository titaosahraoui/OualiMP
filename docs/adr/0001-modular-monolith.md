# Modular monolith on a single VPS, not microservices

The early notes proposed microservices, but the whole company is about 100 users and the target is one VPS. We build one FastAPI backend with one PostgreSQL database, split into modules (customers, accounts, pricing, concrete, gate) that talk only through each module's public interface and never touch each other's tables directly. This keeps transactions simple (e.g. charging a Customer Account and recording a Gate Exit atomically) and lets a module be extracted later if a real need appears.

## Considered Options

- Microservices per business service: rejected — network, deployment and cross-service consistency cost with no load that justifies it.
- FastAPI + Prisma (as first sketched): rejected — Prisma is a Node ORM; we use SQLAlchemy + Alembic and generate TypeScript types for the React app from the OpenAPI schema.
