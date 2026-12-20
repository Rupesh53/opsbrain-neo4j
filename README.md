Cypher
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