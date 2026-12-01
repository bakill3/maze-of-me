"""Hand-written lines characters fall back on when the AI is unavailable or unusable.

Each character has its own voice: the Child is small and direct, the Archivist precise and
patient, the Shadow sharp but never cruel. Every line passes the quality check in llm/quality.py.
"""

REPLIES = {
    "child": [
        "Every room here is made of something you once loved. Do you recognise this one?",
        "You used to hum when you walked. You stopped. Why did you stop?",
        "I kept the drawings. All of them. You said they were bad, but I kept them.",
        "Can you stay a minute? Nobody stays.",
        "I'm not sad. I'm just waiting. I'm good at waiting.",
        "Do you still like the same songs? I hope you do.",
    ],
    "archivist": [
        "Are you sure that's the whole story? The file says otherwise.",
        "People in your life leave marks on these shelves. Some are still wet.",
        "You keep saying that. I wonder who you're trying to convince.",
        "I don't judge what I keep. I only keep it.",
        "Third drawer down. Your handwriting. You meant to come back for it.",
        "Take your time. The archive has nowhere else to be.",
    ],
    "shadow": [
        "What would you do differently, if no one was watching?",
        "The walls are thin now. Say what you actually mean.",
        "You're closer to the centre than you think. And closer to me.",
        "I'm not your enemy. I'm the part of you that takes notes.",
        "You looked away again. I always notice when you look away.",
        "Funny. That's exactly what I'd have said, if I were scared.",
    ],
}
# When the player seems to be going through something hard, every character speaks like this.
GENTLE = [
    "It's alright. You don't have to say anything. Sit with me a while.",
    "You're safe here. Nothing in this room is going to hurt you.",
    "Whatever it is, you don't have to carry it by yourself.",
    "Breathe with me. In, and out. There's no hurry at all.",
]
