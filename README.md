# 🎬 ReelAI – AI-Powered Instagram Reels Analyzer

ReelAI is an AI-powered web application designed to analyze Instagram Reels engagement and predict the viral potential of short-form video content using Machine Learning.

The application helps content creators understand engagement patterns, analyze reel performance, discover trending topics, and make data-driven content decisions.

---

## 🚀 Key Features

- **Reel Analysis:** Analyze Instagram Reels using views, likes, comments, and shares.
- **Viral Prediction:** Use Machine Learning to predict the potential of a reel to go viral.
- **Trending Topics:** Explore popular content topics and identify potential content opportunities.
- **Insights Dashboard:** View engagement information and performance analytics through visual representations.
- **Analysis History:** Store and review previously analyzed reels.
- **Database Integration:** Store reel information and analysis results using SQLite.
- **User Interface:** Simple and interactive web interface built using HTML, CSS, and Flask.

---

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web application framework |
| Machine Learning | Viral potential prediction |
| Scikit-learn | Machine Learning implementation |
| SQLite | Database management |
| SQLAlchemy | Database interaction |
| HTML5 | Frontend structure |
| CSS3 | Frontend styling |
| JavaScript | Frontend interactivity |

---

## 📊 How ReelAI Works

1. The user enters reel engagement information.
2. The application collects views, likes, comments, shares, and topic details.
3. The information is processed by the application.
4. The Machine Learning model analyzes the provided information.
5. The application generates a viral potential prediction.
6. The analysis results are stored for future reference.
7. Users can explore insights and previous analysis results through the dashboard.

---

## 📁 Project Structure

```text
ReelAI/
│
├── app.py
├── reel.py
├── reels_data.csv
├── requirements.txt
│
├── templates/
│   ├── dashboard.html
│   ├── index.html
│   ├── login.html
│   └── admin.html
│
├── static/
│   ├── css/
│   ├── js/
│   └── images/
│
└── README.md
```

*Note: Adjust the folder and file names above to match your actual project structure.*

---

## ⚙️ Installation and Setup

Follow these steps to run ReelAI on your local machine.

### 1. Clone the Repository

```bash
git clone https://github.com/Ravi16122002/Reel-Analyser.git
```

### 2. Navigate to the Project Directory

```bash
cd Reel-Analyser/reels
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

### 4. Activate the Virtual Environment

For Windows:

```bash
venv\Scripts\activate
```

For macOS/Linux:

```bash
source venv/bin/activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Run the Application

```bash
python app.py
```

### 7. Open in Browser

Visit:

```text
http://127.0.0.1:5000/
```

---

## 🎯 Project Objectives

- Understand social media engagement patterns.
- Apply Machine Learning to social media analytics.
- Predict the viral potential of short-form video content.
- Provide useful insights for content creators.
- Demonstrate the practical integration of Python, Flask, databases, and Machine Learning.

---

## 🔮 Future Enhancements

- Instagram API integration for automatic reel data collection.
- Advanced Machine Learning models for improved predictions.
- Real-time trending topic analysis.
- Advanced engagement visualization.
- Content recommendation system.
- Improved user and administrator management.

---

## 👨‍💻 Developer

**Ravi B K**

MCA Student | Aspiring Software Developer

Department of Computer Science

---

## 📌 Project Information

**Project Name:** ReelAI – Instagram Reels Analyzer

**Project Type:** Academic / Portfolio Project

**Domain:** Artificial Intelligence and Machine Learning

**Primary Language:** Python

---

⭐ If you find this project interesting, consider giving this repository a star!
