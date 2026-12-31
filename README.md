# MAZIWA
### Dairy Processing & Management System

**Smarter Dairy. Better Business.**

MAZIWA is a modern Dairy Processing & Management System developed to streamline dairy operations through one integrated digital platform.

Designed to support efficient dairy business management, MAZIWA brings together milk reception, production, inventory, sales and administration, helping dairy businesses improve operational visibility, accountability and decision-making.

**Powered by Code-Break Technologies.**

---

## Overview

Dairy processing involves multiple interconnected operations, from receiving raw milk to processing, managing finished products, monitoring inventory and handling sales.

MAZIWA provides a centralized platform for managing these activities, reducing reliance on disconnected manual processes and improving access to operational information.

## Key Features

### 1. Dashboard
- Centralized operational overview.
- Quick access to important dairy management functions.
- Business activity monitoring.

### 2. Milk Reception
- Record incoming milk deliveries.
- Capture milk reception information.
- Maintain digital milk reception records.

### 3. Production Management
- Manage dairy production activities.
- Record production batches.
- Monitor processing operations.

### 4. Inventory Management
- Monitor available inventory.
- Record stock movements.
- Support inventory adjustments.
- Maintain inventory visibility.

### 5. Sales Management
- Record sales transactions.
- Maintain sales records.
- Monitor business sales activity.

### 6. Administration
- Employee account management.
- Department management.
- Role management.
- User account administration.

---

## 📸 System Screenshots

Explore the MAZIWA Dairy Processing & Management System.

### Login Page

![MAZIWA Login Page](screenshots/login.png)

### Management Dashboard

![MAZIWA Management Dashboard](screenshots/dashboard.png)

### Inventory Management

![MAZIWA Inventory Management](screenshots/inventory.png)

---

## Technology Stack

MAZIWA is built using:

| Technology | Purpose |
|---|---|
| Python | Backend development |
| Flask | Web application framework |
| MySQL | Database management |
| SQLAlchemy | Database ORM |
| Flask-Login | User authentication |
| HTML5 | Frontend structure |
| CSS3 | Interface styling |
| JavaScript | Frontend interactions |
| Bootstrap-independent custom CSS | Interface styling |

---

## Design & Branding

MAZIWA uses a modern dairy-inspired visual identity.

**Brand Colours**

- Deep Navy: `#142D3A`
- Dairy Teal: `#159A91`
- Fresh Mint: `#DDF3ED`
- Warm Cream: `#F8F6EF`
- Soft Gold: `#D9AD62`

**Tagline:** Smarter Dairy. Better Business.

---

## Installation & Setup

### Requirements

- Python 3.10 or later
- MySQL Server
- pip
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/abelkip/maziwa-dairy-management.git
```

### 2. Navigate to the Project

```bash
cd maziwa-dairy-management
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\Activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root directory.

Configure the required application and database environment variables according to the configuration in `app.py`.

Never commit your `.env` file or expose database credentials and application secret keys.

### 6. Create the Database

Create a MySQL database named:

```sql
CREATE DATABASE maziwa_db;
```

Configure the database connection using your local MySQL credentials.

### 7. Create the Administrator Account

Run:

```bash
flask --app app create-admin
```

Follow the prompts to create the initial System Administrator account.

### 8. Start the Application

```bash
python app.py
```

Open your browser:

```text
http://127.0.0.1:5002
```

---

## Project Structure

```text
MAZIWA/
│
├── app.py
├── requirements.txt
├── .gitignore
├── README.md
│
├── screenshots/
│   ├── login.png
│   ├── dashboard.png
│   └── inventory.png
│
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── administration.html
│   ├── milk_reception.html
│   ├── production.html
│   ├── inventory.html
│   └── sales.html
│
└── static/
    ├── css/
    │   └── style.css
    │
    ├── js/
    │   └── script.js
    │
    └── images/
        └── Logo.png
```

---

## Security

MAZIWA uses authentication and environment-based configuration to support secure application operation.

Security considerations include:

- Password hashing.
- Authenticated user sessions.
- CSRF protection.
- Environment-based secret configuration.
- Database credential protection.

Production deployments should additionally use HTTPS, secure session configuration, database backups and appropriate access controls.

---

## Project Information

**Product:** MAZIWA  
**Category:** Dairy Processing & Management  
**Developer:** Code-Break Technologies  
**Tagline:** Smarter Dairy. Better Business.  
**Repository:** https://github.com/abelkip/maziwa-dairy-management

---

## Developer

**Code-Break Technologies**

*Innovate. Connect. Transform.*

Email: kiprutoabel09@gmail.com

---

© 2026 Code-Break Technologies. All rights reserved.
