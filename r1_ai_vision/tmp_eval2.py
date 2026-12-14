import cv2, numpy as np, collections
import accuracy_test as at
rng = np.random.default_rng(11)
# old classifier on centre crop
corr=wrong=0
for name in at.BASE_HUE:
    for _ in range(120):
        _, padded, centre = at.make_roi(name, rng)
        got = at.classify_old(centre)
        corr += got == name
        wrong += got not in (name, "Unknown")
print("old+centre", corr, "/720  wrong", wrong)

# temporal majority vote on a fixed scene with independent sensor noise
def sequence_scores(name, frames=15):
    # same object, re-render background each time (noise differs) by seeding jitter
    votes=[]
    for i in range(frames):
        _, padded, centre = at.make_roi(name, np.random.default_rng(1000+i))
        votes.append(at.classify_new(centre))
    c=collections.Counter(votes)
    return c.most_common(1)[0][0], votes

seq_corr=0; per_corr=0
rng2=np.random.default_rng(5)
names=list(at.BASE_HUE)*40
for n,name in enumerate(names):
    got, votes = sequence_scores(name)
    seq_corr += got==name
    per_corr += votes[0]==name
print("per-frame", per_corr, "/", len(names), " majority-15", seq_corr, "/", len(names))
