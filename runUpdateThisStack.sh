#!/bin/bash



# STEP 1: Create necessary files and directories
# ==============================================
mkdir -p ./_DATA/{postgres,spill}
touch .env
sudo chown 1000:1000 ./_DATA




# STEP 2: Generate DBGATE_PASSWORD if it doesn't exist
# ====================================================
if [ ! -f .env ] || ! grep -q "^DBGATE_PASSWORD=" .env; then
    echo "Generating DBGATE credentials..."
    DBGATE_PASSWORD="$(openssl rand -hex 32)"
    DBGATE_AUTH_HEADER="$(echo -n "dbgate:$DBGATE_PASSWORD" | base64 -w 0)"

    # Only add newline if file doesn't end with one
    [ -f .env ] && [ -n "$(tail -c1 .env 2>/dev/null)" ] && echo "" >> .env
    echo "DBGATE_PASSWORD=$DBGATE_PASSWORD" >> .env
    echo "DBGATE_AUTH_HEADER=$DBGATE_AUTH_HEADER" >> .env
    echo "DBGATE credentials added to .env"
fi




# STEP 3: Generate polyscanner credentials
# ========================================
if ! grep -q "^POLYSCANNER_ADMIN_PASSWORD=" .env; then
    echo "Generating the GUI administrator account..."
    grep -q "^POLYSCANNER_ADMIN_EMAIL=" .env || echo "POLYSCANNER_ADMIN_EMAIL=admin@polyscanner.local" >> .env
    echo "POLYSCANNER_ADMIN_PASSWORD=$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-20)" >> .env
fi





# STEP 4: Run the stack
# =====================
sudo docker network create --subnet=172.18.0.0/24 external
sudo docker-compose down
sudo docker-compose up -d --build --force-recreate






# Wait for PostgreSQL, then migrate and make the admin account
# match .env
echo "Waiting for PostgreSQL..."
for _ in $(seq 1 120); do
    sudo docker exec polyscanner-postgres pg_isready -U polyscanner -q && break
    sleep 1
done
sudo docker-compose exec -T polyscanner-django python3 manage.py migrate --noinput
sudo docker-compose exec -T polyscanner-django python3 manage.py ensure_admin



sudo docker-compose exec -T polyscanner-django python3 manage.py ingest_status
