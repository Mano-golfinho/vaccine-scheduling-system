# Vaccine Scheduling System

A RESTful backend application built with Java and Spring Boot for managing vaccine scheduling. The application provides endpoints for user management (patients and caregivers), vaccine inventory, and appointment bookings.

## Architecture & Tech Stack

The system is designed for high availability, high concurrency, and scalability:
- **Application Framework**: Spring Boot 2.7
- **Database**: PostgreSQL (handling transactions and concurrency control via `FOR UPDATE SKIP LOCKED`)
- **Caching**: Redis (for rapid pre-flight checks and atomic dose counting)
- **Authentication**: JWT tokens with shared Redis revocation for multi-node logout
- **Connection Pooling**: HikariCP
- **Load Balancing**: Nginx

## Prerequisites

- Java 11 or higher
- Maven
- Docker and Docker Compose (recommended for deployment)
- Python 3.9+ with the dependencies in `requirements.txt` (for the test suite)

## Running the Application

### Multi-Node Deployment (Recommended)

The easiest way to run the application in a production-like distributed environment is using Docker Compose. This sets up an Nginx load balancer (port 80), three application instances, a PostgreSQL server, and a Redis server.

```bash
# Build the application using Maven
mvn clean package -DskipTests

# Start the cluster in detached mode
docker-compose up --build -d
```
The API will be available at `http://localhost`.

### Running Tests

Run the tests against a disposable API instance with its own PostgreSQL and
Redis. The scripts attempt to cancel known bookings after each test. Test
accounts, availability, and vaccine inventory remain in the instance.

```bash
# Install the test dependencies
python3 -m pip install -r requirements.txt

# Check authentication and reservation correctness
python3 src/test/test_auth.py --target http://localhost
python3 src/test/test_reservation.py --target http://localhost

# Run one burst of 1,000 patients competing for 100 doses and 100 caregivers
python3 src/test/test_concurrency.py --target http://localhost
```

The concurrency test reports the booking count and elapsed time. Each script
accepts `--timeout` in seconds. To discover all tests, run
`VACCINE_TEST_BASE_URL=http://localhost python3 -m unittest discover -s src/test -v`.
Discovery skips the API tests when the target is unset.

### Stopping the Cluster

```bash
# Stop and remove containers and networks
docker-compose down
```

## System Highlights

- **Authentication**: JWT tokens support routing across multiple nodes; logout records a token digest in shared Redis until expiry. Authentication rejects tokens when the revocation store is unavailable. Redis uses append-only persistence and a named volume so logout records survive container restarts.
- **Concurrency Control**: Implemented robust concurrency handling using a combination of Redis atomic decrements (fast path) and PostgreSQL `FOR UPDATE SKIP LOCKED` (source of truth) to prevent overselling of vaccine doses under heavy load.
- **Resource Management**: Extensively refactored database interactions to use `try-with-resources`, ensuring no connection or statement leaks occur during high traffic or error conditions.
