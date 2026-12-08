import argparse, re
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--question",required=True)
    a=p.parse_args()
    docs=[]
    for path in Path("../corpus").glob("*.md"):
        docs.append((path.name,path.read_text(errors="ignore")))
    if not docs:
        print("No markdown documents found; run from prototype directory.")
        return
    vec=TfidfVectorizer(stop_words="english")
    matrix=vec.fit_transform([x[1] for x in docs]+[a.question])
    scores=cosine_similarity(matrix[-1],matrix[:-1]).ravel()
    idx=scores.argmax()
    print("Retrieved:",docs[idx][0],"score:",round(float(scores[idx]),3))
    print("Context:",docs[idx][1][:1200])
    print("NOTE: no versioning, ACL, table parsing, citations, abstention or action safety.")
if __name__=="__main__": main()
