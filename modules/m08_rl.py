"""Module 8: Reinforcement learning - a Q-learning traffic-signal agent.

Environment : one 2-road intersection (North-South vs East-West) simulated step by step.
State       : (queue bucket NS, queue bucket EW, current green phase, emergency vehicle waiting?)
Actions     : 0 = KEEP the current green, 1 = SWITCH the green to the other road
              (switching costs one step of all-red lost time, like a real yellow phase).
Reward      : the table from the project brief
              +10 waiting vehicles decreased      +20 worst queue (congestion) decreased
              -5  unnecessary red (green given to an empty road while the other road waits)
              -20 emergency vehicle delayed (its road is red)
"""
import numpy as np
import pandas as pd

KEEP, SWITCH = 0, 1
ACTION_NAMES = ["KEEP green", "SWITCH green"]
DISCHARGE = 3            # vehicles that can leave per green step
QUEUE_CAP = 40
EDGES = [1, 3, 6, 10, 15]  # queue-length bucket edges -> 6 buckets (0..5)
N_B = len(EDGES) + 1
STEPS = 200
FIXED_PERIOD = 8          # fixed-time plan: switch every 8 steps (7 green + 1 lost)
PHASE_NAMES = ["NS", "EW"]
EM_NAMES = ["none", "NS", "EW"]


def bucket(q):
    return int(np.searchsorted(EDGES, q, side="right"))


class Intersection:
    """Demand (arrivals, emergency vehicles) is pre-generated from the seed, so every
    controller evaluated with the same seed faces exactly the same traffic."""

    def __init__(self, lam_ns, lam_ew, seed, steps=STEPS, p_emergency=0.03):
        rng = np.random.default_rng(seed)
        self.arr = np.stack([rng.poisson(lam_ns, steps), rng.poisson(lam_ew, steps)], axis=1)
        ev = rng.random(steps) < p_emergency
        self.em_events = np.where(ev, rng.integers(0, 2, steps), -1)
        self.steps = steps
        self.reset()

    def reset(self):
        self.q, self.phase, self.t, self.em = np.zeros(2, int), 0, 0, -1
        self.total_wait = self.em_delay = self.switches = 0
        return self.state()

    def state(self):
        return (bucket(self.q[0]), bucket(self.q[1]), self.phase, self.em + 1)

    def step(self, action):
        q_before, worst_before = self.q.sum(), self.q.max()
        if action == SWITCH:
            self.phase ^= 1                       # all-red lost time: nobody is discharged this step
            self.switches += 1
        else:
            n = min(self.q[self.phase], DISCHARGE)
            self.q[self.phase] -= n
            if self.em == self.phase:
                self.em = -1                      # emergency vehicle gets through
        unnecessary_red = (self.q[self.phase] == 0 and self.q[1 - self.phase] > 0 and action == KEEP)
        self.q = np.minimum(self.q + self.arr[self.t], QUEUE_CAP)
        if self.em == -1 and self.em_events[self.t] >= 0:
            self.em = int(self.em_events[self.t])
        reward = 0.0
        reward += 10 if self.q.sum() < q_before else 0
        reward += 20 if self.q.max() < worst_before else 0
        reward -= 5 if unnecessary_red else 0
        delayed = self.em >= 0 and self.em != self.phase
        reward -= 20 if delayed else 0
        self.total_wait += int(self.q.sum())
        self.em_delay += int(delayed)
        self.t += 1
        return self.state(), reward, self.t >= self.steps


# ------------------------------ controllers --------------------------------
def fixed_time_policy(env):
    """Traditional programming: a hard-coded timer, blind to traffic."""
    return SWITCH if (env.t + 1) % FIXED_PERIOD == 0 else KEEP


def run_episode(env, policy):
    env.reset()
    done, total = False, 0.0
    while not done:
        _, r, done = env.step(policy(env))
        total += r
    return {"avg_queue": env.total_wait / env.steps, "emergency_delay_steps": env.em_delay,
            "switches": env.switches, "reward": total}


class QAgent:
    def __init__(self, alpha=0.15, gamma=0.95, seed=0):
        self.Q = np.zeros((N_B, N_B, 2, 3, 2))
        self.alpha, self.gamma, self.rng = alpha, gamma, np.random.default_rng(seed)

    def act(self, s, eps=0.0):
        if self.rng.random() < eps:
            return int(self.rng.integers(2))
        q = self.Q[s]
        return int(self.rng.choice(np.flatnonzero(q == q.max())))   # random tie-break

    def update(self, s, a, r, s2, done):
        target = r + (0.0 if done else self.gamma * self.Q[s2].max())
        self.Q[s + (a,)] += self.alpha * (target - self.Q[s + (a,)])

    def greedy_policy(self):
        return lambda env: int(np.argmax(self.Q[env.state()]))


def train(episodes=3000, seed=0):
    """Epsilon-greedy Q-learning; every episode has a different demand pattern (random arrival rates)."""
    rng = np.random.default_rng(seed)
    agent = QAgent(seed=seed)
    rewards = []
    for ep in range(episodes):
        eps = max(0.02, 1.0 - ep / (0.7 * episodes))
        env = Intersection(rng.uniform(0.3, 1.5), rng.uniform(0.3, 1.5), seed=int(rng.integers(1 << 30)))
        s, done, total = env.reset(), False, 0.0
        while not done:
            a = agent.act(s, eps)
            s2, r, done = env.step(a)
            agent.update(s, a, r, s2, done)
            s, total = s2, total + r
        rewards.append(total)
    return agent, rewards


def evaluate(agent, n_episodes=200, seed=12345):
    """Same unseen demand for every controller."""
    rng = np.random.default_rng(seed)
    rows = {"Fixed-time (8-step cycle)": [], "Q-learning agent": []}
    for _ in range(n_episodes):
        lam_ns, lam_ew, s = rng.uniform(0.3, 1.5), rng.uniform(0.3, 1.5), int(rng.integers(1 << 30))
        rows["Fixed-time (8-step cycle)"].append(run_episode(Intersection(lam_ns, lam_ew, s), fixed_time_policy))
        rows["Q-learning agent"].append(run_episode(Intersection(lam_ns, lam_ew, s), agent.greedy_policy()))
    summary = pd.DataFrame({k: pd.DataFrame(v).mean() for k, v in rows.items()}).T.round(2)
    return summary


def q_table_frame(agent):
    """Q-table as a DataFrame (one row per visited state)."""
    recs = []
    for idx in np.ndindex(*agent.Q.shape[:-1]):
        q = agent.Q[idx]
        if np.any(q != 0):
            recs.append({"queue NS bucket": idx[0], "queue EW bucket": idx[1], "green": PHASE_NAMES[idx[2]],
                         "emergency": EM_NAMES[idx[3]], "Q(keep)": round(q[0], 2), "Q(switch)": round(q[1], 2),
                         "best action": ACTION_NAMES[int(np.argmax(q))]})
    return pd.DataFrame(recs)


def example_decisions(agent):
    """Readable decisions of the learned policy for situations an engineer would check."""
    cases = [("NS green, NS queue empty, EW queue long", (0, 4, 0, 0)),
             ("NS green, NS queue long, EW queue short", (4, 1, 0, 0)),
             ("EW green, EW queue empty, NS queue long", (4, 0, 1, 0)),
             ("Both queues medium, NS green", (2, 2, 0, 0)),
             ("Emergency vehicle on EW, NS green", (2, 2, 0, 2)),
             ("Emergency vehicle on NS, NS green", (2, 2, 0, 1))]
    return [{"Situation": name, "Learned decision": ACTION_NAMES[int(np.argmax(agent.Q[s]))],
             "Q(keep)": round(float(agent.Q[s][0]), 1), "Q(switch)": round(float(agent.Q[s][1]), 1)}
            for name, s in cases]


def smooth(x, k=50):
    return np.convolve(x, np.ones(k) / k, mode="valid")


def reward_figure(rewards):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(rewards, alpha=0.25, label="episode reward")
    ax.plot(np.arange(49, len(rewards)), smooth(rewards), lw=2, label="50-episode average")
    ax.set_xlabel("training episode")
    ax.set_ylabel("total reward")
    ax.set_title("Q-learning: reward during training")
    ax.legend()
    fig.tight_layout()
    return fig


def comparison_figure(summary):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.4))
    for a, col, title in zip(ax, ["avg_queue", "emergency_delay_steps", "reward"],
                             ["Average vehicles waiting (lower is better)", "Steps an emergency vehicle waited (lower)",
                              "Reward per episode (higher)"]):
        a.bar(["Fixed-time", "Q-learning"], summary[col].values, color=["#9aa0a6", "#1a73e8"])
        a.set_title(title, fontsize=9)
        for i, v in enumerate(summary[col].values):
            a.text(i, v, f"{v:.1f}", ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    return fig
