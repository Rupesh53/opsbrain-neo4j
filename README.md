Cypher testing 
// Create infrastructure
MERGE (aks:Infrastructure {
    name: 'AKS-01',
    type: 'AKS'
})

MERGE (sql:Infrastructure {
    name: 'Azure-SQL-01',
    type: 'Azure SQL'
})

MERGE (kafka:Infrastructure {
    name: 'Kafka-01',
    type: 'Kafka'
})

// Create applications
MERGE (appA:Application {
    name: 'Orders-API'
})

MERGE (appB:Application {
    name: 'Payments-API'
})

// Applications run on AKS
MERGE (appA)-[:RUNS_ON]->(aks)
MERGE (appB)-[:RUNS_ON]->(aks)

// Application dependencies
MERGE (appA)-[:DEPENDS_ON]->(sql)
MERGE (appA)-[:DEPENDS_ON]->(kafka)
MERGE (appB)-[:DEPENDS_ON]->(sql)

MATCH (n)-[r]->(m)
RETURN n, r, m




# Neo4j Kubernetes YAML Auto-Discovery MVP

A local Windows-friendly MVP that reads Kubernetes YAML files, discovers Deployments, Services, namespaces and inferred service dependencies, then writes the graph to Neo4j.

## Requirements
- Windows 10/11
- Docker Desktop running
- Python 3.10+
- PowerShell

## 1. Start Neo4j

From PowerShell:

```powershell
docker run -d --name neo4j-devops -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/DevOps12345 neo4j:5
```

If the container already exists, start it instead:

```powershell
docker start neo4j-devops
```

Open http://localhost:7474 and sign in:
- Username: `neo4j`
- Password: `xxxx`

This password is for local experimentation only.

## 2. Create and activate Python environment

Extract this ZIP, open PowerShell in the extracted folder, then run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If script activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 3. Run discovery

```powershell
python k8s_discovery.py
```

Expected summary:
- 1 namespace
- 2 deployments
- 3 services
- inferred dependencies from `KAFKA_BROKERS` and `DATABASE_HOST`

## 4. Inspect the graph

In Neo4j Browser (http://localhost:7474), run:

```cypher
MATCH (a)-[r]->(b)
WHERE a:K8sDeployment OR a:K8sService
RETURN a, r, b
```

To inspect inferred dependencies:

```cypher
MATCH (app:K8sDeployment)-[r:DEPENDS_ON_SERVICE]->(s:K8sService)
RETURN app.name AS application,
       s.name AS dependent_service,
       r.environment_variable AS discovered_from,
       r.confidence AS confidence
```

## Notes and limitations
- The parser handles basic Kubernetes `Deployment` and `Service` YAML documents.
- Service-to-Deployment selector matches are based on all selector key/value pairs matching pod-template labels.
- Dependencies inferred from environment-variable values are heuristics, not proof of live network traffic.
- This sample does not resolve ConfigMaps, Secrets, Helm templates, custom resources, external databases, or runtime traffic.
- Do not put real credentials or production secrets in sample YAML.
