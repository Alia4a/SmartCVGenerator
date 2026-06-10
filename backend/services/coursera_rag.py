"""
Coursera RAG — local retrieval layer for the Career Roadmap feature.

Uses a seeded corpus of ~100 well-known Coursera courses and a pure-Python
TF-IDF + cosine-similarity engine (no numpy / sklearn required).

Public API:
    rag_search(query, n=3)  →  list of CourseCard-shaped dicts
    merge_courses(api, rag, max_total=3)  →  deduplicated list (API first)
"""
from __future__ import annotations

import logging
import math
import re
from collections import Counter
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)

# ── Stop-word list (English + common course-text noise) ───────────
_STOP = {
    "a", "an", "the", "and", "or", "for", "in", "of", "to", "with",
    "is", "are", "be", "by", "as", "at", "on", "from", "that", "this",
    "it", "i", "you", "we", "how", "what", "which", "your", "its",
    "their", "course", "learn", "learning", "introduction", "intro",
    "basics", "fundamentals", "essentials", "professional", "certificate",
    "specialization", "using", "get", "getting", "started",
}

# ══════════════════════════════════════════════════════════════════
# CORPUS  (~100 real Coursera courses, accurate slugs)
# ══════════════════════════════════════════════════════════════════

_CORPUS: List[Dict[str, Any]] = [

    # ── Data Science ──────────────────────────────────────────────
    {
        "title": "IBM Data Science Professional Certificate",
        "institution": "IBM", "slug": "ibm-data-science",
        "description": "Python SQL machine learning data visualization capstone project data science tools IBM",
        "category": "data science", "rating": 4.6, "duration": "~10 months",
    },
    {
        "title": "Python for Data Science, AI & Development",
        "institution": "IBM", "slug": "python-for-applied-data-science-ai",
        "description": "Python programming data science AI pandas numpy matplotlib web scraping APIs",
        "category": "data science python", "rating": 4.5, "duration": "~25 hours",
    },
    {
        "title": "Data Analysis with Python",
        "institution": "IBM", "slug": "data-analysis-with-python",
        "description": "data analysis wrangling pandas numpy scipy regression correlation exploratory analysis",
        "category": "data science", "rating": 4.7, "duration": "~15 hours",
    },
    {
        "title": "Data Visualization with Python",
        "institution": "IBM", "slug": "python-for-data-visualization",
        "description": "data visualization matplotlib seaborn plotly folium dashboards charts python",
        "category": "data science", "rating": 4.5, "duration": "~15 hours",
    },
    {
        "title": "Databases and SQL for Data Science with Python",
        "institution": "IBM", "slug": "sql-data-science",
        "description": "SQL database relational queries SELECT JOIN Python DB2 SQLite data science",
        "category": "data science database sql", "rating": 4.7, "duration": "~20 hours",
    },
    {
        "title": "Applied Machine Learning in Python",
        "institution": "University of Michigan", "slug": "python-machine-learning",
        "description": "machine learning scikit-learn classification regression clustering cross-validation feature engineering",
        "category": "machine learning data science", "rating": 4.6, "duration": "~34 hours",
    },
    {
        "title": "Applied Data Science with Python Specialization",
        "institution": "University of Michigan", "slug": "applied-data-science-with-python",
        "description": "data science python text mining social network analysis applied machine learning",
        "category": "data science", "rating": 4.6, "duration": "~5 months",
    },
    {
        "title": "Data Science Methodology",
        "institution": "IBM", "slug": "data-science-methodology",
        "description": "CRISP-DM data science process methodology problem solving analytics workflow business",
        "category": "data science", "rating": 4.6, "duration": "~6 hours",
    },
    {
        "title": "Statistics with Python Specialization",
        "institution": "University of Michigan", "slug": "statistics-with-python",
        "description": "statistics hypothesis testing confidence intervals regression sampling distributions python",
        "category": "statistics data science", "rating": 4.7, "duration": "~3 months",
    },
    {
        "title": "Mathematics for Machine Learning and Data Science",
        "institution": "DeepLearning.AI", "slug": "mathematics-for-machine-learning-and-data-science",
        "description": "linear algebra calculus probability statistics mathematical foundations ML data science",
        "category": "mathematics machine learning", "rating": 4.6, "duration": "~4 months",
    },

    # ── Machine Learning / AI ─────────────────────────────────────
    {
        "title": "Machine Learning Specialization",
        "institution": "Stanford / DeepLearning.AI", "slug": "machine-learning",
        "description": "supervised learning unsupervised learning recommender systems reinforcement learning regression decision trees neural networks",
        "category": "machine learning AI", "rating": 4.9, "duration": "~3 months",
    },
    {
        "title": "Deep Learning Specialization",
        "institution": "DeepLearning.AI", "slug": "deep-learning",
        "description": "neural networks deep learning backpropagation CNNs RNNs optimization hyperparameter tuning",
        "category": "deep learning AI", "rating": 4.9, "duration": "~5 months",
    },
    {
        "title": "AI For Everyone",
        "institution": "DeepLearning.AI", "slug": "ai-for-everyone",
        "description": "artificial intelligence strategy business AI projects machine learning workflow non-technical",
        "category": "AI business", "rating": 4.8, "duration": "~6 hours",
    },
    {
        "title": "Generative AI with Large Language Models",
        "institution": "Amazon / DeepLearning.AI", "slug": "generative-ai-with-llms",
        "description": "LLM generative AI transformer fine-tuning prompt engineering RLHF deployment production",
        "category": "generative AI LLM", "rating": 4.7, "duration": "~3 weeks",
    },
    {
        "title": "Machine Learning with Python",
        "institution": "IBM", "slug": "machine-learning-with-python",
        "description": "machine learning Python scikit-learn classification regression clustering SVM decision tree",
        "category": "machine learning", "rating": 4.6, "duration": "~13 hours",
    },
    {
        "title": "AI Product Management Specialization",
        "institution": "Duke University", "slug": "ai-product-management",
        "description": "AI product management data strategy ethical AI team leadership product roadmap business impact",
        "category": "AI management product", "rating": 4.6, "duration": "~3 months",
    },

    # ── Deep Learning / NLP ───────────────────────────────────────
    {
        "title": "Neural Networks and Deep Learning",
        "institution": "DeepLearning.AI", "slug": "neural-networks-deep-learning",
        "description": "neural networks deep learning backpropagation activation functions forward propagation binary classification",
        "category": "deep learning", "rating": 4.9, "duration": "~24 hours",
    },
    {
        "title": "Natural Language Processing Specialization",
        "institution": "DeepLearning.AI", "slug": "natural-language-processing-tensorflow",
        "description": "NLP natural language processing sentiment analysis named entity recognition attention transformers BERT",
        "category": "NLP deep learning", "rating": 4.8, "duration": "~4 months",
    },
    {
        "title": "Convolutional Neural Networks",
        "institution": "DeepLearning.AI", "slug": "convolutional-neural-networks",
        "description": "CNN computer vision object detection face recognition neural style transfer ResNet YOLO",
        "category": "deep learning computer vision", "rating": 4.8, "duration": "~35 hours",
    },
    {
        "title": "TensorFlow Developer Professional Certificate",
        "institution": "DeepLearning.AI", "slug": "tensorflow-in-practice",
        "description": "TensorFlow deep learning image recognition NLP time series sequences production deployment",
        "category": "deep learning tensorflow", "rating": 4.7, "duration": "~4 months",
    },
    {
        "title": "ChatGPT Prompt Engineering for Developers",
        "institution": "DeepLearning.AI", "slug": "chatgpt-prompt-engineering-for-developers",
        "description": "prompt engineering ChatGPT GPT-4 API LLM application development summarization inference transformation",
        "category": "generative AI prompt engineering LLM", "rating": 4.8, "duration": "~2 weeks",
    },
    {
        "title": "Sequence Models",
        "institution": "DeepLearning.AI", "slug": "nlp-sequence-models",
        "description": "RNN LSTM GRU sequence models word embeddings attention mechanisms NLP speech recognition",
        "category": "deep learning NLP", "rating": 4.8, "duration": "~37 hours",
    },

    # ── Cloud Computing ───────────────────────────────────────────
    {
        "title": "AWS Cloud Technical Essentials",
        "institution": "Amazon Web Services", "slug": "aws-cloud-technical-essentials",
        "description": "AWS cloud computing EC2 S3 RDS Lambda IAM VPC networking services architecture",
        "category": "cloud AWS", "rating": 4.7, "duration": "~15 hours",
    },
    {
        "title": "Google Cloud Fundamentals: Core Infrastructure",
        "institution": "Google Cloud", "slug": "gcp-fundamentals",
        "description": "Google Cloud Platform GCP Compute Engine Cloud Storage BigQuery networking IAM deployment",
        "category": "cloud GCP Google", "rating": 4.6, "duration": "~9 hours",
    },
    {
        "title": "Microsoft Azure Fundamentals AZ-900",
        "institution": "Microsoft", "slug": "azure-fundamentals",
        "description": "Microsoft Azure cloud services virtual machines storage networking security compliance AZ-900 certification",
        "category": "cloud Azure Microsoft", "rating": 4.7, "duration": "~9 hours",
    },
    {
        "title": "AWS Fundamentals Specialization",
        "institution": "Amazon Web Services", "slug": "aws-fundamentals",
        "description": "AWS fundamentals cloud architecture migration security addressing going serverless",
        "category": "cloud AWS", "rating": 4.6, "duration": "~4 months",
    },
    {
        "title": "Introduction to Cloud Computing",
        "institution": "IBM", "slug": "introduction-to-cloud",
        "description": "cloud computing IaaS PaaS SaaS public private hybrid cloud infrastructure deployment models",
        "category": "cloud", "rating": 4.6, "duration": "~13 hours",
    },
    {
        "title": "Preparing for Google Cloud Certification: Cloud Data Engineer",
        "institution": "Google Cloud", "slug": "gcp-data-engineer",
        "description": "BigQuery Dataflow Pub/Sub Cloud Bigtable data pipelines ETL streaming batch processing GCP certification",
        "category": "cloud data engineering GCP", "rating": 4.6, "duration": "~4 months",
    },
    {
        "title": "Architecting with Google Kubernetes Engine",
        "institution": "Google Cloud", "slug": "gcp-kubernetes",
        "description": "Kubernetes GKE containers pods deployments services networking load balancing Google Cloud",
        "category": "cloud Kubernetes DevOps", "rating": 4.5, "duration": "~3 months",
    },
    {
        "title": "DevOps on AWS",
        "institution": "Amazon Web Services", "slug": "devops-on-aws",
        "description": "DevOps AWS CodePipeline CodeBuild CodeDeploy CI/CD automation infrastructure as code CloudFormation",
        "category": "DevOps AWS cloud", "rating": 4.7, "duration": "~4 months",
    },

    # ── DevOps / Infrastructure ───────────────────────────────────
    {
        "title": "IBM DevOps and Software Engineering Professional Certificate",
        "institution": "IBM", "slug": "devops-and-software-engineering",
        "description": "DevOps agile CI/CD Docker Kubernetes microservices test-driven development TDD BDD monitoring",
        "category": "DevOps software engineering", "rating": 4.6, "duration": "~9 months",
    },
    {
        "title": "Introduction to DevOps",
        "institution": "IBM", "slug": "intro-to-devops",
        "description": "DevOps culture continuous integration deployment agile lean CALMS automation collaboration",
        "category": "DevOps", "rating": 4.6, "duration": "~9 hours",
    },
    {
        "title": "Introduction to Containers with Docker, Kubernetes & OpenShift",
        "institution": "IBM", "slug": "introduction-to-containers-with-docker-kubernetes-and-openshift",
        "description": "Docker containers Kubernetes OpenShift container orchestration microservices deployment scaling",
        "category": "DevOps containers Kubernetes Docker", "rating": 4.7, "duration": "~14 hours",
    },
    {
        "title": "Continuous Integration and Continuous Delivery (CI/CD)",
        "institution": "IBM", "slug": "continuous-integration-and-continuous-delivery-ci-cd",
        "description": "CI/CD pipeline automation GitHub Actions Jenkins Travis testing deployment continuous delivery",
        "category": "DevOps CI/CD", "rating": 4.5, "duration": "~13 hours",
    },
    {
        "title": "Git and GitHub Essentials",
        "institution": "IBM", "slug": "git-and-github-essentials",
        "description": "Git version control GitHub branching merging pull requests collaboration open source workflows",
        "category": "DevOps version control", "rating": 4.6, "duration": "~10 hours",
    },
    {
        "title": "Site Reliability Engineering: Measuring and Managing Reliability",
        "institution": "Google", "slug": "site-reliability-engineering-slos",
        "description": "SRE site reliability engineering SLO SLI error budgets monitoring alerting Google infrastructure",
        "category": "DevOps SRE infrastructure", "rating": 4.6, "duration": "~10 hours",
    },

    # ── Cybersecurity ─────────────────────────────────────────────
    {
        "title": "Google Cybersecurity Certificate",
        "institution": "Google", "slug": "google-cybersecurity",
        "description": "cybersecurity threat detection incident response network security SIEM Python automation security operations",
        "category": "cybersecurity", "rating": 4.8, "duration": "~6 months",
    },
    {
        "title": "IBM Cybersecurity Analyst Professional Certificate",
        "institution": "IBM", "slug": "ibm-cybersecurity-analyst",
        "description": "cybersecurity threat intelligence vulnerability assessment penetration testing compliance SIEM incident response",
        "category": "cybersecurity", "rating": 4.6, "duration": "~8 months",
    },
    {
        "title": "Cybersecurity for Everyone",
        "institution": "University of Maryland", "slug": "cybersecurity-for-everyone",
        "description": "cybersecurity risk management threats vulnerabilities cryptography policy governance awareness",
        "category": "cybersecurity", "rating": 4.7, "duration": "~12 hours",
    },
    {
        "title": "IT Security: Defense against the digital dark arts",
        "institution": "Google", "slug": "it-security",
        "description": "IT security encryption PKI authentication authorization network security best practices defence",
        "category": "cybersecurity IT security", "rating": 4.8, "duration": "~30 hours",
    },
    {
        "title": "Introduction to Cybersecurity Tools & Cyber Attacks",
        "institution": "IBM", "slug": "introduction-to-cybersecurity-tools--cyber-attacks",
        "description": "cybersecurity malware phishing social engineering SIEM firewalls intrusion detection history attacks",
        "category": "cybersecurity", "rating": 4.6, "duration": "~16 hours",
    },
    {
        "title": "Ethical Hacking Essentials",
        "institution": "EC-Council", "slug": "ethical-hacking-essentials",
        "description": "ethical hacking penetration testing footprinting scanning enumeration vulnerability exploitation",
        "category": "cybersecurity ethical hacking penetration testing", "rating": 4.4, "duration": "~13 hours",
    },
    {
        "title": "Network Security & Database Vulnerabilities",
        "institution": "IBM", "slug": "network-security-database-vulnerabilities",
        "description": "network security TCP/IP OSI model database vulnerabilities SQL injection firewall IDS IPS",
        "category": "cybersecurity network", "rating": 4.5, "duration": "~14 hours",
    },

    # ── Software Engineering ───────────────────────────────────────
    {
        "title": "Algorithms Specialization",
        "institution": "Stanford University", "slug": "algorithms",
        "description": "algorithms graph search shortest paths data structures divide conquer dynamic programming NP-completeness",
        "category": "algorithms software engineering", "rating": 4.9, "duration": "~4 months",
    },
    {
        "title": "Data Structures and Algorithms Specialization",
        "institution": "UC San Diego", "slug": "data-structures",
        "description": "data structures algorithms graphs dynamic programming binary search trees hash tables sorting",
        "category": "algorithms data structures", "rating": 4.6, "duration": "~8 months",
    },
    {
        "title": "Software Design and Architecture Specialization",
        "institution": "University of Alberta", "slug": "software-design-architecture",
        "description": "software design architecture patterns object-oriented design UML microservices service-oriented design",
        "category": "software engineering design", "rating": 4.7, "duration": "~4 months",
    },
    {
        "title": "Object Oriented Programming in Java Specialization",
        "institution": "UC San Diego", "slug": "object-oriented-java",
        "description": "Java object-oriented programming inheritance polymorphism data structures GUI geographic mapping",
        "category": "software engineering Java", "rating": 4.6, "duration": "~5 months",
    },
    {
        "title": "Agile Development and Scrum",
        "institution": "University of Minnesota", "slug": "agile-development-and-scrum",
        "description": "agile Scrum sprint planning retrospective backlog user stories Kanban XP DevOps agile project management",
        "category": "agile project management software", "rating": 4.5, "duration": "~13 hours",
    },
    {
        "title": "Software Engineering: Introduction",
        "institution": "University of British Columbia", "slug": "software-engineering-introduction",
        "description": "software engineering process testing debugging refactoring async programming REST APIs version control",
        "category": "software engineering", "rating": 4.5, "duration": "~13 hours",
    },

    # ── Web / Mobile Development ──────────────────────────────────
    {
        "title": "HTML, CSS, and Javascript for Web Developers",
        "institution": "Johns Hopkins University", "slug": "html-css-javascript-for-web-developers",
        "description": "HTML5 CSS3 JavaScript web development Bootstrap responsive design AJAX jQuery frontend",
        "category": "web development frontend", "rating": 4.7, "duration": "~40 hours",
    },
    {
        "title": "Full-Stack Web Development with React Specialization",
        "institution": "Hong Kong University of Science & Technology", "slug": "full-stack-react",
        "description": "React Redux Bootstrap Node.js Express MongoDB REST API full-stack web development frontend backend",
        "category": "web development full-stack React", "rating": 4.6, "duration": "~4 months",
    },
    {
        "title": "React Basics",
        "institution": "Meta", "slug": "react-basics",
        "description": "React JavaScript frontend components state props JSX hooks event handling UI development",
        "category": "web development React frontend", "rating": 4.6, "duration": "~26 hours",
    },
    {
        "title": "Django for Everybody Specialization",
        "institution": "University of Michigan", "slug": "django",
        "description": "Django Python web development ORM forms authentication REST API deployment templates views",
        "category": "web development Python Django backend", "rating": 4.8, "duration": "~4 months",
    },
    {
        "title": "Meta Back-End Developer Professional Certificate",
        "institution": "Meta", "slug": "meta-back-end-developer",
        "description": "Python Django REST API MySQL version control Linux command line testing backend developer",
        "category": "backend web development Python", "rating": 4.6, "duration": "~8 months",
    },
    {
        "title": "Android App Development Specialization",
        "institution": "Vanderbilt University", "slug": "android-programming",
        "description": "Android Java mobile app development activities fragments UI design services broadcast receivers",
        "category": "mobile development Android", "rating": 4.4, "duration": "~6 months",
    },
    {
        "title": "Programming for Everybody (Getting Started with Python)",
        "institution": "University of Michigan", "slug": "python",
        "description": "Python programming variables loops functions conditionals files dictionaries beginner",
        "category": "programming Python", "rating": 4.8, "duration": "~19 hours",
    },
    {
        "title": "Python 3 Programming Specialization",
        "institution": "University of Michigan", "slug": "python-3-programming",
        "description": "Python 3 OOP files APIs sorting lambdas exceptions classes inheritance",
        "category": "programming Python", "rating": 4.7, "duration": "~5 months",
    },

    # ── Database / Data Engineering ───────────────────────────────
    {
        "title": "Databases: Relational Databases and SQL",
        "institution": "Stanford University", "slug": "databases-relational-databases-and-sql",
        "description": "relational databases SQL SELECT JOIN subqueries NULL views transactions constraints schema design",
        "category": "database SQL", "rating": 4.9, "duration": "~14 hours",
    },
    {
        "title": "Introduction to Databases for Back-End Development",
        "institution": "Meta", "slug": "intro-to-databases-back-end-development",
        "description": "database design MySQL relational SQL CRUD stored procedures transactions normalization backend",
        "category": "database backend", "rating": 4.7, "duration": "~26 hours",
    },
    {
        "title": "NoSQL, Big Data, and Spark Foundations",
        "institution": "IBM", "slug": "nosql-big-data-and-spark-foundations",
        "description": "NoSQL MongoDB Cassandra Redis Hadoop Spark big data distributed systems HDFS MapReduce",
        "category": "database big data NoSQL", "rating": 4.6, "duration": "~16 hours",
    },
    {
        "title": "IBM Data Engineering Professional Certificate",
        "institution": "IBM", "slug": "ibm-data-engineer",
        "description": "data engineering ETL pipelines data lakes warehouses NoSQL SQL Spark Airflow Kafka Hadoop",
        "category": "data engineering", "rating": 4.6, "duration": "~14 months",
    },

    # ── Business / Project Management ─────────────────────────────
    {
        "title": "Google Project Management Certificate",
        "institution": "Google", "slug": "google-project-management",
        "description": "project management planning execution stakeholders risk agile Scrum waterfall PMP career",
        "category": "project management business", "rating": 4.8, "duration": "~6 months",
    },
    {
        "title": "Business Analytics Specialization",
        "institution": "Wharton / UPenn", "slug": "business-analytics",
        "description": "business analytics data analysis customer segmentation people analytics operations financial modeling",
        "category": "business analytics data", "rating": 4.5, "duration": "~5 months",
    },
    {
        "title": "Digital Transformation",
        "institution": "BCG", "slug": "bcg-rise",
        "description": "digital transformation strategy technology leadership change management innovation agile organization",
        "category": "business digital transformation management", "rating": 4.6, "duration": "~10 hours",
    },
    {
        "title": "Strategic Management and Innovation Specialization",
        "institution": "Copenhagen Business School", "slug": "strategic-management-innovation",
        "description": "strategy competitive advantage business model innovation strategic planning Porter analysis",
        "category": "business strategy management", "rating": 4.5, "duration": "~4 months",
    },
    {
        "title": "Introduction to Operations Management",
        "institution": "Wharton / UPenn", "slug": "operations-management-introduction",
        "description": "operations management process analysis productivity quality inventory supply chain lean six sigma",
        "category": "operations management business", "rating": 4.7, "duration": "~22 hours",
    },
    {
        "title": "Excel Skills for Business Specialization",
        "institution": "Macquarie University", "slug": "excel-skills-for-business",
        "description": "Excel spreadsheets formulas pivot tables VLOOKUP charts data analysis financial modelling",
        "category": "business data analysis Excel", "rating": 4.8, "duration": "~4 months",
    },
    {
        "title": "Leadership and Management",
        "institution": "Yale University", "slug": "leadership-and-management",
        "description": "leadership management team motivation decision making communication influence organizational behavior",
        "category": "management leadership business", "rating": 4.7, "duration": "~3 months",
    },

    # ── Finance ───────────────────────────────────────────────────
    {
        "title": "Financial Markets",
        "institution": "Yale University", "slug": "financial-markets-global",
        "description": "financial markets stocks bonds derivatives portfolio risk management investment behavioral finance Yale",
        "category": "finance investment", "rating": 4.8, "duration": "~33 hours",
    },
    {
        "title": "Financial Accounting",
        "institution": "Wharton / UPenn", "slug": "wharton-financial-accounting",
        "description": "financial accounting balance sheet income statement cash flow GAAP ratio analysis corporate finance",
        "category": "finance accounting", "rating": 4.8, "duration": "~18 hours",
    },
    {
        "title": "Finance for Non-Finance Professionals",
        "institution": "Rice University", "slug": "finance-for-non-finance-professionals",
        "description": "finance budgeting NPV IRR cash flow financial statements ROI investment business finance",
        "category": "finance business", "rating": 4.7, "duration": "~10 hours",
    },
    {
        "title": "Fintech: Finance Industry Transformation and Regulation",
        "institution": "University of Hong Kong", "slug": "fintech",
        "description": "fintech blockchain cryptocurrency digital payments insurtech regtech robo-advisors lending",
        "category": "finance fintech technology", "rating": 4.5, "duration": "~15 hours",
    },

    # ── Digital Marketing ─────────────────────────────────────────
    {
        "title": "Google Digital Marketing & E-commerce Certificate",
        "institution": "Google", "slug": "google-digital-marketing-ecommerce",
        "description": "digital marketing SEO SEM email marketing social media analytics e-commerce Google Ads Shopify",
        "category": "digital marketing", "rating": 4.8, "duration": "~6 months",
    },
    {
        "title": "Digital Marketing Specialization",
        "institution": "University of Illinois", "slug": "digital-marketing",
        "description": "digital marketing analytics SEO social media marketing content strategy brand measurement ROI",
        "category": "digital marketing", "rating": 4.5, "duration": "~8 months",
    },
    {
        "title": "Social Media Marketing Specialization",
        "institution": "Northwestern University", "slug": "social-media-marketing",
        "description": "social media marketing Facebook Instagram Twitter LinkedIn content audience engagement analytics strategy",
        "category": "digital marketing social media", "rating": 4.5, "duration": "~6 months",
    },

    # ── Emerging Tech ─────────────────────────────────────────────
    {
        "title": "Blockchain Basics",
        "institution": "University at Buffalo", "slug": "blockchain-basics",
        "description": "blockchain distributed ledger consensus algorithms smart contracts Ethereum Bitcoin cryptography decentralized",
        "category": "blockchain technology", "rating": 4.5, "duration": "~11 hours",
    },
    {
        "title": "Internet of Things & Embedded Systems",
        "institution": "UC Irvine", "slug": "iot",
        "description": "IoT embedded systems sensors microcontrollers Arduino Raspberry Pi networking protocols smart devices",
        "category": "IoT embedded systems hardware", "rating": 4.5, "duration": "~4 months",
    },
    {
        "title": "Robotics Specialization",
        "institution": "University of Pennsylvania", "slug": "robotics",
        "description": "robotics aerial vehicles computational motion planning mobility estimation and learning perception",
        "category": "robotics engineering", "rating": 4.5, "duration": "~6 months",
    },

    # ── Saudi / Arab Market Relevance ─────────────────────────────
    {
        "title": "Supply Chain Logistics",
        "institution": "Rutgers University", "slug": "supply-chain-logistics",
        "description": "supply chain logistics transportation warehousing inventory procurement procurement management operations",
        "category": "supply chain logistics management", "rating": 4.6, "duration": "~8 hours",
    },
    {
        "title": "Healthcare Organizations: Three Perspectives",
        "institution": "Johns Hopkins", "slug": "the-healthcare-delivery-system",
        "description": "healthcare management hospital operations quality improvement patient safety policy leadership",
        "category": "healthcare management", "rating": 4.6, "duration": "~8 hours",
    },
    {
        "title": "Construction Engineering and Management Specialization",
        "institution": "Columbia University", "slug": "construction-engineering-management",
        "description": "construction management project planning cost estimation scheduling contracts risk quality control",
        "category": "construction engineering management", "rating": 4.6, "duration": "~4 months",
    },
    {
        "title": "English for Career Development",
        "institution": "University of Pennsylvania", "slug": "careerdevelopment",
        "description": "English communication professional career resumes cover letters interviews networking business writing",
        "category": "English communication career", "rating": 4.8, "duration": "~17 hours",
    },
]


# ══════════════════════════════════════════════════════════════════
# PURE-PYTHON TF-IDF ENGINE
# ══════════════════════════════════════════════════════════════════

_INDEX: Dict[str, List[Tuple[int, float]]] = {}  # term → [(doc_idx, weight)]
_DOC_NORMS: List[float] = []
_INDEX_BUILT = False


def _tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return [w for w in words if w not in _STOP and len(w) > 1]


def _build_index() -> None:
    global _INDEX, _DOC_NORMS, _INDEX_BUILT

    # Tokenize — title weighted 3× to boost exact-title matches
    doc_token_counts: List[Counter] = []
    for doc in _CORPUS:
        text = (
            f"{doc['title']} {doc['title']} {doc['title']} "
            f"{doc['description']} {doc['category']}"
        )
        doc_token_counts.append(Counter(_tokenize(text)))

    N = len(_CORPUS)

    # IDF: log((N+1)/(df+1)) + 1
    df: Dict[str, int] = {}
    for counts in doc_token_counts:
        for term in counts:
            df[term] = df.get(term, 0) + 1

    idf: Dict[str, float] = {
        term: math.log((N + 1) / (count + 1)) + 1
        for term, count in df.items()
    }

    # TF-IDF vectors + norms
    doc_vectors: List[Dict[str, float]] = []
    for counts in doc_token_counts:
        total = sum(counts.values()) or 1
        vec: Dict[str, float] = {}
        for term, cnt in counts.items():
            vec[term] = (cnt / total) * idf.get(term, 1.0)
        doc_vectors.append(vec)

    norms = [
        math.sqrt(sum(v * v for v in vec.values())) or 1.0
        for vec in doc_vectors
    ]

    # Build inverted index
    index: Dict[str, List[Tuple[int, float]]] = {}
    for i, vec in enumerate(doc_vectors):
        for term, weight in vec.items():
            index.setdefault(term, []).append((i, weight))

    _INDEX = index
    _DOC_NORMS = norms
    _INDEX_BUILT = True


# ── Public API ────────────────────────────────────────────────────

def rag_search(query: str, n: int = 3) -> List[Dict[str, Any]]:
    """
    Search the local Coursera corpus using TF-IDF cosine similarity.
    Returns up to `n` CourseCard-shaped dicts sorted by relevance.
    """
    global _INDEX_BUILT
    if not _INDEX_BUILT:
        _build_index()

    tokens = _tokenize(query)
    if not tokens:
        return []

    q_counts = Counter(tokens)
    q_total = sum(q_counts.values()) or 1

    # Accumulate dot-product scores via inverted index
    scores: Dict[int, float] = {}
    for term, cnt in q_counts.items():
        q_tf = cnt / q_total
        for doc_idx, doc_weight in _INDEX.get(term, []):
            scores[doc_idx] = scores.get(doc_idx, 0.0) + q_tf * doc_weight

    # Normalise by doc norms
    for doc_idx in scores:
        scores[doc_idx] /= _DOC_NORMS[doc_idx]

    top = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:n]

    results = []
    for idx, score in top:
        if score < 0.005:
            continue
        c = _CORPUS[idx]
        results.append({
            "title":       c["title"],
            "institution": c["institution"],
            "url":         f"https://www.coursera.org/learn/{c['slug']}",
            "rating":      c.get("rating"),
            "duration":    c.get("duration"),
        })

    return results


def merge_courses(
    api_results: List[Dict[str, Any]],
    rag_results: List[Dict[str, Any]],
    max_total: int = 3,
) -> List[Dict[str, Any]]:
    """
    Merge API (live) and RAG (local) course results.
    API results are preferred (fresher); RAG fills remaining slots.
    Deduplication is case-insensitive on title.
    """
    seen: set = set()
    merged: List[Dict[str, Any]] = []

    for course in api_results + rag_results:
        key = course.get("title", "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            merged.append(course)
            if len(merged) >= max_total:
                break

    return merged
