"""Curated topics with reference concepts.

Used three ways: (1) the LLM gets reference concepts as grounding for question
generation and scoring, (2) demo mode draws questions from here, (3) the learning
engine uses the short explanations. Questions are indexed by tier:
1 = foundational (difficulty 1-2), 2 = applied (3), 3 = advanced (4-5).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Topic:
    key: str
    name: str
    concepts: tuple[str, ...]
    explanation: str
    questions: dict[int, tuple[str, ...]] = field(default_factory=dict)
    diagnostic: str = ""
    skills: tuple[str, ...] = ()  # resume skills that make this topic relevant


def tier(difficulty: int) -> int:
    return 1 if difficulty <= 2 else 2 if difficulty == 3 else 3


T = Topic

AI_ML = [
    T("overfitting", "Overfitting and generalization",
      ("training vs validation error gap", "model complexity", "regularization", "more data or augmentation",
       "cross-validation", "early stopping"),
      "Overfitting happens when a model learns noise in the training data, so training error is low but "
      "validation error is high. Controls include simpler models, regularization, more data, and early stopping.",
      {1: ("What is overfitting, and how would you notice it while training a model?",),
       2: ("Your model has 99% training accuracy but 70% validation accuracy. Walk me through how you would fix it.",),
       3: ("How do regularization, data augmentation and early stopping each reduce overfitting, and when would you "
           "prefer one over the others?",)},
      "In simple terms, what does it mean when a model does well on training data but poorly on new data?",
      ("machine learning", "scikit-learn", "pytorch", "tensorflow", "keras", "deep learning")),
    T("gradient_descent", "Gradient descent",
      ("loss function", "gradient as direction of steepest increase", "learning rate", "convergence",
       "stochastic and mini-batch variants", "local minima and saddle points"),
      "Gradient descent minimizes a loss by repeatedly stepping opposite the gradient. The learning rate sets the "
      "step size; mini-batch variants trade gradient accuracy for speed.",
      {1: ("Explain gradient descent in your own words.",),
       2: ("What happens if the learning rate is too high or too low, and how would you choose it?",),
       3: ("Compare SGD with momentum and Adam. Why does Adam often converge faster, and when might SGD generalize "
           "better?",)},
      "If you were walking downhill in fog, how would you decide which way to step? How does that relate to "
      "training a model?",
      ("machine learning", "pytorch", "tensorflow", "deep learning", "neural networks")),
    T("bias_variance", "Bias-variance trade-off",
      ("bias as underfitting", "variance as sensitivity to training data", "total error decomposition",
       "model complexity", "ensembles"),
      "Bias is error from overly simple assumptions; variance is error from sensitivity to the particular training "
      "set. Increasing complexity usually lowers bias and raises variance.",
      {1: ("What do bias and variance mean for a machine learning model?",),
       2: ("How do bagging and boosting affect bias and variance differently?",),
       3: ("How does the bias-variance picture change for very large neural networks, for example with double "
           "descent?",)},
      "Would a straight line fitted to curved data be an example of high bias or high variance? Why?",
      ("machine learning", "statistics")),
    T("metrics", "Evaluation metrics",
      ("precision", "recall", "F1 score", "ROC-AUC", "class imbalance", "confusion matrix", "threshold choice"),
      "Accuracy misleads on imbalanced data. Precision measures how many predicted positives are right; recall "
      "measures how many real positives were found; the threshold trades one for the other.",
      {1: ("What is the difference between precision and recall?",),
       2: ("For fraud detection with 1% fraud, which metrics would you report and why not accuracy?",),
       3: ("When would you prefer PR-AUC over ROC-AUC, and how would you choose an operating threshold?",)},
      "If a model predicts 'no fraud' for every transaction, what would its accuracy be on data with 1% fraud?",
      ("machine learning", "data science")),
    T("transformers", "Transformers and attention",
      ("self-attention", "queries, keys and values", "positional encoding", "multi-head attention",
       "encoder vs decoder", "context window cost"),
      "Transformers use self-attention to let each token weigh every other token. Queries are matched against "
      "keys to weight values; positional encodings supply word order.",
      {1: ("What problem does attention solve compared with older sequence models like RNNs?",),
       2: ("Explain queries, keys and values in self-attention.",),
       3: ("Why does attention cost grow quadratically with sequence length, and what approaches reduce it?",)},
      "When you read a sentence, how do you decide which earlier words matter for the current word?",
      ("nlp", "transformers", "llm", "hugging face", "deep learning", "langchain")),
    T("regularization", "Regularization",
      ("L1 penalty and sparsity", "L2 penalty and weight shrinkage", "dropout", "penalty strength tuning"),
      "Regularization adds a cost for complexity. L1 pushes weights to exactly zero (feature selection); L2 shrinks "
      "them smoothly; dropout randomly removes units during training.",
      {1: ("What is regularization and why do we use it?",),
       2: ("What is the practical difference between L1 and L2 regularization?",),
       3: ("Why does dropout act like an ensemble, and how is inference handled with dropout?",)},
      "Why might adding a penalty on large weights help a model work better on new data?",
      ("machine learning", "deep learning")),
]

TECHNICAL = [
    T("sql_joins", "SQL joins",
      ("inner join", "left/right outer join", "join condition", "NULLs from unmatched rows", "indexes on join keys"),
      "Joins combine rows from tables on a condition. INNER keeps matches only; LEFT keeps all left rows and fills "
      "NULLs where the right side has no match.",
      {1: ("What is the difference between an INNER JOIN and a LEFT JOIN?",),
       2: ("How would you find customers who have never placed an order?",),
       3: ("A join between two large tables is slow. How would you diagnose and speed it up?",)},
      "If you have a list of students and a list of exam results, how would you see students who did not sit the exam?",
      ("sql", "postgresql", "mysql", "database")),
    T("oop", "Object-oriented programming",
      ("encapsulation", "inheritance", "polymorphism", "abstraction", "composition over inheritance"),
      "OOP organizes code around objects that bundle data and behaviour. Encapsulation hides state, polymorphism "
      "lets one interface have many implementations.",
      {1: ("Explain the four pillars of object-oriented programming.",),
       2: ("When would you choose composition over inheritance? Give an example.",),
       3: ("How does polymorphism help keep code open for extension but closed for modification?",)},
      "Can you describe a real-world object and what data and actions it would have in code?",
      ("java", "python", "c++", "c#", "oop")),
    T("rest_api", "REST API design",
      ("resources and URIs", "HTTP methods", "status codes", "statelessness", "idempotency", "versioning"),
      "REST models data as resources accessed with standard HTTP methods. GET is safe, PUT and DELETE are "
      "idempotent, and status codes communicate outcomes.",
      {1: ("What makes an API RESTful?",),
       2: ("Which HTTP methods are idempotent, and why does it matter for retries?",),
       3: ("How would you design pagination, filtering and versioning for a public API?",)},
      "What is the difference between GET and POST requests?",
      ("rest", "api", "fastapi", "django", "flask", "express", "node.js", "spring")),
    T("processes_threads", "Processes and threads",
      ("separate memory spaces", "shared memory in threads", "context switching", "race conditions", "locks",
       "GIL in Python"),
      "Processes have separate memory; threads share memory within a process. Shared memory makes threads cheap "
      "to communicate but exposes race conditions that need synchronization.",
      {1: ("What is the difference between a process and a thread?",),
       2: ("What is a race condition, and how do you prevent one?",),
       3: ("In Python, when would you use multiprocessing, threading, or asyncio?",)},
      "If two people edit the same document at once without coordination, what can go wrong?",
      ("operating systems", "python", "java", "concurrency")),
    T("http_web", "How the web works",
      ("DNS resolution", "TCP and TLS handshake", "HTTP request/response", "caching", "CDNs"),
      "Loading a page involves DNS lookup, a TCP connection, a TLS handshake for HTTPS, then HTTP requests; "
      "caches and CDNs cut repeat latency.",
      {1: ("What happens when you type a URL into a browser and press Enter?",),
       2: ("How does HTTPS protect data in transit?",),
       3: ("How would you reduce page load time for users far from your servers?",)},
      "What does a browser need to know before it can talk to a website's server?",
      ("networking", "web", "javascript", "react")),
    T("git", "Version control with Git",
      ("commits and branches", "merge vs rebase", "conflict resolution", "pull requests"),
      "Git tracks snapshots as commits; branches are movable pointers. Merging preserves history, rebasing rewrites "
      "it into a straight line.",
      {1: ("Why do teams use Git branches?",),
       2: ("What is the difference between merge and rebase?",),
       3: ("How would you recover a commit that was lost after a bad rebase?",)},
      "How would you keep track of different versions of an essay you are writing?",
      ("git", "github")),
]

SOFTWARE_ENGINEERING = [
    T("system_design", "System design basics",
      ("requirements and scale estimates", "load balancing", "caching", "database choice", "horizontal scaling",
       "bottlenecks"),
      "System design starts from requirements and load estimates, then chooses components such as load balancers, "
      "caches and data stores, and identifies bottlenecks.",
      {1: ("How would you design a simple URL shortener?",),
       2: ("Your service gets ten times more traffic overnight. What breaks first and how would you scale it?",),
       3: ("Design a notification system that sends millions of messages per day reliably.",)},
      "What parts does a basic web application need to store and serve data to users?",
      ("system design", "microservices", "aws", "docker", "kubernetes")),
    T("testing", "Software testing",
      ("unit tests", "integration tests", "end-to-end tests", "mocking", "test pyramid", "regression"),
      "Unit tests check small pieces in isolation, integration tests check components together, and end-to-end "
      "tests check user flows. Most tests should be fast unit tests.",
      {1: ("What is the difference between unit and integration tests?",),
       2: ("When should you mock a dependency, and when is mocking harmful?",),
       3: ("How would you build a testing strategy for a service that depends on a flaky third-party API?",)},
      "How would you check that a calculator function adds numbers correctly?",
      ("pytest", "jest", "testing", "junit")),
    T("design_patterns", "Design patterns and SOLID",
      ("single responsibility", "dependency inversion", "factory", "strategy", "observer"),
      "SOLID principles keep modules focused and replaceable; patterns like Strategy and Factory are reusable "
      "solutions to recurring design problems.",
      {1: ("What does the single responsibility principle mean?",),
       2: ("Explain the Strategy pattern with an example from code you have written or seen.",),
       3: ("How does dependency inversion make code easier to test? Show with an example.",)},
      "Why might a class that does many unrelated things be hard to change?",
      ("java", "c#", "python", "oop")),
    T("caching", "Caching",
      ("cache hit and miss", "TTL and invalidation", "write-through vs write-back", "cache stampede", "Redis"),
      "Caches store results close to the consumer. The hard part is invalidation: deciding when cached data is "
      "stale.",
      {1: ("Why do applications use a cache?",),
       2: ("How would you keep a cache consistent with the database?",),
       3: ("What is a cache stampede and how do you prevent it?",)},
      "Why do browsers keep copies of images from websites you have visited?",
      ("redis", "memcached", "system design")),
    T("ci_cd", "CI/CD and deployment",
      ("continuous integration", "automated tests in pipeline", "containers", "blue-green or canary deploys",
       "rollback"),
      "CI runs builds and tests on every change; CD automates releases. Canary and blue-green deploys reduce the "
      "blast radius of a bad release.",
      {1: ("What is continuous integration?",),
       2: ("How would you set up a pipeline for a Python web service?",),
       3: ("How do canary deployments work, and what metrics decide a rollback?",)},
      "Why is it risky to release software by copying files to a server by hand?",
      ("docker", "github actions", "jenkins", "kubernetes", "ci/cd")),
]

DSA = [
    T("hashing", "Arrays and hash maps",
      ("O(1) average lookup", "hash collisions", "two-sum pattern", "frequency counting", "space-time trade-off"),
      "Hash maps give average constant-time lookup by hashing keys to buckets; many array problems become linear "
      "time by trading memory for speed.",
      {1: ("How does a hash map achieve fast lookups?",),
       2: ("Find two numbers in an array that add up to a target. What is your approach and its complexity?",),
       3: ("Find the length of the longest substring without repeating characters. Explain your approach.",)},
      "If you had to check whether a name appears in a huge list many times, how could you make it faster?",
      ("python", "java", "c++", "algorithms")),
    T("trees", "Trees and binary search trees",
      ("BST ordering property", "traversals", "height and balance", "recursion", "O(log n) when balanced"),
      "A binary search tree keeps smaller keys left and larger keys right, giving logarithmic search when balanced.",
      {1: ("What is a binary search tree, and what are inorder, preorder and postorder traversals?",),
       2: ("How would you check whether a binary tree is a valid BST?",),
       3: ("Find the lowest common ancestor of two nodes in a binary tree. What is the complexity?",)},
      "How would you organize a phone book so you can find a name quickly?",
      ("algorithms", "data structures")),
    T("graphs", "Graphs, BFS and DFS",
      ("adjacency list", "BFS for shortest path in unweighted graphs", "DFS", "visited set", "cycle detection"),
      "BFS explores level by level and finds shortest paths in unweighted graphs; DFS goes deep first and suits "
      "cycle detection and topological sorting.",
      {1: ("What is the difference between BFS and DFS?",),
       2: ("How would you find the shortest path between two people in a social network?",),
       3: ("How would you detect a cycle in a directed graph and produce a topological order?",)},
      "If you are in a maze, what strategies could you use to find the exit?",
      ("algorithms", "graph")),
    T("dynamic_programming", "Dynamic programming",
      ("overlapping subproblems", "optimal substructure", "memoization", "tabulation", "state definition"),
      "Dynamic programming solves problems with overlapping subproblems by storing results; the key step is "
      "defining the state and transition.",
      {1: ("What is dynamic programming and how is it different from plain recursion?",),
       2: ("Solve the climbing stairs problem and explain the state and transition.",),
       3: ("Explain how you would solve the 0/1 knapsack problem and reduce its memory use.",)},
      "If computing the 10th Fibonacci number repeats work, how could you avoid repeating it?",
      ("algorithms", "competitive programming")),
    T("complexity", "Complexity and sorting",
      ("Big-O notation", "time vs space", "O(n log n) comparison sorts", "stability", "best/average/worst case"),
      "Big-O describes how cost grows with input size. Comparison sorts cannot beat O(n log n) in the worst case.",
      {1: ("What does Big-O notation tell you?",),
       2: ("Compare quicksort and merge sort. When would you choose each?",),
       3: ("Why can't comparison sorts beat O(n log n), and how do counting and radix sort get around it?",)},
      "If a list doubles in size, how much longer might it take to search through it item by item?",
      ("algorithms",)),
]

HR = [
    T("introduction", "Self-introduction",
      ("relevant background", "key achievements", "link to the role", "concise structure"),
      "A strong introduction is 60–90 seconds: who you are, two or three relevant achievements, and why this role.",
      {1: ("Please introduce yourself and tell me about your background.",),
       2: ("Walk me through your resume and highlight what is most relevant to this role.",),
       3: ("Tell me about yourself in a way that shows why you are the strongest fit for this position.",)}),
    T("motivation", "Motivation and fit",
      ("knowledge of the company", "alignment with role", "specific reasons", "career direction"),
      "Good answers connect specific facts about the company and role to your own goals and skills.",
      {1: ("Why are you interested in this role?",),
       2: ("Why should we hire you over other candidates?",),
       3: ("Where do you see this role taking your career in the next three to five years?",)}),
    T("strengths_weaknesses", "Strengths and weaknesses",
      ("specific strength with example", "genuine weakness", "steps taken to improve", "self-awareness"),
      "Name a real strength backed by evidence and a real weakness with concrete steps you are taking.",
      {1: ("What are your greatest strengths?",),
       2: ("What is a weakness you are actively working on?",),
       3: ("What feedback have you received that changed how you work?",)}),
    T("expectations", "Work style and expectations",
      ("preferred work environment", "handling feedback", "learning approach", "professional values"),
      "Describe how you work best with concrete examples, and show flexibility.",
      {1: ("What kind of work environment helps you do your best work?",),
       2: ("How do you handle critical feedback from a manager?",),
       3: ("Describe a time your values conflicted with a decision at work. What did you do?",)}),
]

BEHAVIORAL = [
    T("conflict", "Handling conflict",
      ("Situation", "Task", "Action", "Result", "empathy", "resolution outcome"),
      "Use STAR: set the situation, your task, the specific actions you took, and a measurable result.",
      {1: ("Tell me about a disagreement you had with a teammate. How did you handle it?",),
       2: ("Describe a time you had to work with someone whose style was very different from yours.",),
       3: ("Tell me about a time you had to push back on a senior person's decision.",)}),
    T("failure", "Learning from failure",
      ("ownership", "specific mistake", "what changed afterwards", "measurable improvement"),
      "Own the mistake, explain its impact honestly, and show the concrete change you made afterwards.",
      {1: ("Tell me about a time you failed at something.",),
       2: ("Describe a project that did not go as planned. What would you do differently?",),
       3: ("Tell me about a decision you made that had a negative impact on others. How did you address it?",)}),
    T("deadlines", "Pressure and prioritization",
      ("prioritization method", "communication with stakeholders", "trade-offs", "outcome"),
      "Show how you prioritized, what you traded off, and how you communicated.",
      {1: ("Tell me about a time you worked under a tight deadline.",),
       2: ("How do you prioritize when everything seems urgent? Give an example.",),
       3: ("Describe a time you had to cut scope to ship on time. How did you decide what to drop?",)}),
    T("leadership", "Leadership and initiative",
      ("taking initiative", "influencing without authority", "supporting others", "result"),
      "Leadership is shown by initiative and influence, not only by title.",
      {1: ("Tell me about a time you took initiative without being asked.",),
       2: ("Describe a time you led a group toward a goal.",),
       3: ("Tell me about a time you changed a team's direction without formal authority.",)}),
    T("teamwork", "Teamwork",
      ("role in the team", "collaboration", "supporting teammates", "shared outcome"),
      "Explain your specific role, how you collaborated, and the shared result.",
      {1: ("Tell me about a successful team project and your role in it.",),
       2: ("Describe a time a teammate was struggling. What did you do?",),
       3: ("Tell me about a time your team disagreed on an approach. How was it resolved and what was your part?",)}),
]

BANK: dict[str, list[Topic]] = {
    "ai_ml": AI_ML,
    "technical": TECHNICAL + SOFTWARE_ENGINEERING[:2] + DSA[:1],
    "software_engineering": SOFTWARE_ENGINEERING + TECHNICAL[2:4],
    "dsa": DSA,
    "hr": HR,
    "behavioral": BEHAVIORAL,
    "custom": TECHNICAL + SOFTWARE_ENGINEERING + AI_ML + DSA,
}

ALL_TOPICS: dict[str, Topic] = {t.key: t for lst in (AI_ML, TECHNICAL, SOFTWARE_ENGINEERING, DSA, HR, BEHAVIORAL)
                                for t in lst}


def topics_for(category: str, resume_skills: list[str] | None = None) -> list[Topic]:
    """Category topics, with ones matching the candidate's resume skills first."""
    topics = list(BANK.get(category, BANK["technical"]))
    if not resume_skills:
        return topics
    skills = {s.lower() for s in resume_skills}

    def relevance(t: Topic) -> int:
        return -sum(1 for s in t.skills if s in skills or any(s in k for k in skills))

    return sorted(topics, key=relevance)


def find_topic(name_or_key: str) -> Topic | None:
    k = name_or_key.lower().strip()
    if k in ALL_TOPICS:
        return ALL_TOPICS[k]
    for t in ALL_TOPICS.values():
        if t.name.lower() == k:
            return t
    return None
