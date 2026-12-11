# **DegreeROI**

DegreeROI is an interactive decision-support platform designed to answer a critical question facing prospective and current college students: Is your degree worth the price?

### **Purpose & Problem Statement**

Higher education is one of the largest financial investments individuals make, yet students and families routinely choose colleges and majors without clear visibility into:

- The true net cost of attendance versus expected career earnings.

- Post-graduation debt loads and realistic payback horizons.

- How return on investment (ROI) varies drastically across fields of study, institution tiers, and geographic regions.

DegreeROI eliminates this gap by aggregating college cost and earnings datasets into a unified analytical tool. It empowers students, academic advisors, and university leadership to evaluate educational pathways using transparent financial metrics rather than guesswork.

### Quick Start for Running Container on Local Machine (Clone to Running on)

### Prerequisites
- [Git](https://git-scm.com/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (with Docker Compose v2)

### 1. Clone the Repository
```bash
git clone https://github.com/Rleslie356/DegreeROI.git
cd DegreeROI
```

### 2. Create and Configure the `.env` File

Before starting the application or opening `localhost:8501`, you must set up your local environment variables:

1. Create a new file named `.env` in the root directory of the project.
2. Open `.env.example`, copy all of its contents, and paste them into your newly created `.env` file.
3. Adjust any credentials if needed (the defaults work out of the box for local runs) and **save** the `.env` file.

*(Alternatively, you can do this via terminal with `cp .env.example .env`)*


### 2. Start the Application Stack
Launch the PostgreSQL 16 database and the Streamlit dashboard containers:
```bash
docker compose up -d
```
> **Note:** On the first startup, PostgreSQL automatically creates the staging table (`01-init.sql`), loads the 30,000 graduate records from `college_major_roi.csv`, and normalizes the schema into 3NF (`02-normalize.sql`). Allow ~10–15 seconds for database initialization to finish before querying.

### 3. Access the Dashboard
Open your browser and navigate to:
```text
http://localhost:8501
```

### 4. Stop & Clean Up
To stop the containers while preserving your database volume:
```bash
docker compose down
```

To stop the containers and reset the database volume completely:
```bash
docker compose down -v
```

### **Key Features**

- **Side-by-Side ROI Comparisons:** Benchmark expected 10-year earnings, net costs, and cumulative ROI across majors, degree categories, and institution tiers.

- **Dynamic Scenario Engine:** Interactive sliders allow users to simulate personalized financial scenarios—adjusting financial aid packages, anticipated student loan debt, and career time horizons.

- **Payback & Breakeven Modeling:** Calculates the exact timeline required to offset educational costs against baseline career earnings.

- **Geographic & Institutional Insights:** Filter programs by state and region to examine in-state value vs. out-of-state penalties.

### **Architecture & Tech Stack**

DegreeROI is built as an end-to-end containerized data pipeline and web application:

- **Orchestration:** Docker Compose coordinates the isolated database, backend, and frontend services.

- **Database:** PostgreSQL storing a normalized relational schema (Graduate, Academics, Money, ROI Targets).

- **ETL Pipeline:** Python-based data cleaning and validation leveraging Kaggle College ROI records compiled from FREOPP, NCES IPEDS, and the U.S. Bureau of Economic Analysis (BEA).

- **Frontend / Dashboard:** Streamlit providing an interactive user interface with intuitive controls, dynamic plots, and data tables.

### **Team ARK**

Developed for IEM 4723 (Information Systems Design):

- Andrew Gungoll

- Ryan Leslie

- Killian Barnes
