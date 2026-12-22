"""Next steps (Hit List #60, v0.13 Life Together): the steps a relationship moves up, one ladder for every pair.

A pair (the user and a companion now; a companion and their partner later) sits on a ladder of steps, each stored with
the day it was reached (table relationship_steps). Romance goes dating, a couple, the first "I love you", meeting their
people, a key to their place, moving in, engaged and married; a friendship goes friends, best friends, a first trip
together and standing up at their wedding. Mentor, family and other have no ladder. The step is never a score: it is
where things stand, said in one plain line on the Character page ("Together 8 months, living together") and in the chat
context, which keeps the companion from acting further along than they are.

"I love you", meeting their people and a key come in any order (`ANY_ORDER`, 1.6.4): each is reached on its own, while
dating or as a couple, and never brings another along. Dating, a couple, living together, engaged and married stay in
order. The app still brings them up in the usual order. A couple need not be exclusive: only seeing each other is a
yes or no of its own (`only_us`), yes for a couple unless their description says otherwise, until the user sets it.

The app decides, the user overrides ("the world exists outside of User", Vanta 2026-10-08):

- A companion with no steps yet starts at one the app picks, with no question asked: from how they know each other
  ("married for ten years" starts at married), else from closeness and the days talked (`start`). A romance the user
  sets weeks in ("Something else" until last night) starts the day they set it, at a couple at most (`turned`).
- Once enough time has passed at a step and closeness is high enough, the consequence engine decides when they bring
  up the next one (choice `steps:when`: soon, in a few weeks or in a couple of months, from the Relationship pace slider,
  their description, their personality sliders and their mood lately). On that day they bring it up in a first text
  (companion/life/openers.py). The user's answer is read from the chat with fixed phrases: yes moves up, "not yet" waits
  and they ask again weeks later, no keeps it where it is for a long while. Only the user's first reply after the ask is
  read whatever it says; a later message counts when it names the step, or is a clear yes or no right after they
  brought it up again (`answer_to`). No answer in a few days counts as not yet.
- The user can raise a step themselves ("can we be exclusive?", "I love you"), caught from the chat with fixed
  phrases the way recommendations are; the engine decides their answer (`steps:answer`) before the reply is written,
  and the reply says it.
- Friends can fall for you: now and then a close friend falls for the user (`steps:falls`, rare on a real life, likelier
  with more drama, never with the switch off or the companion's "just friends" lock on). It is a confession, never a
  silent change: yes makes them a romance at dating (a new character version), no keeps the friendship after a short
  awkward spell (a mood mark). The user can tell a friend how they feel too (`steps:friend_answer`).
- "Something else" has no ladder, and can still become a couple by what is said (`other_turns`, 1.6.1): the user says
  how they feel or asks to be a couple and the engine answers as a friend would (a yes outright once the two have
  kissed, companion/life/firsts.py), or the companion said it in their own words and the user says yes. A yes makes
  them a romance at dating, with a shared memory of the day.
- Steps whose life changes come with later features are brought up as each lands: moving in (companion/life/moving_in.py
  settles where and who moves once it is reached), and the engagement: they propose in person, on an evening out, and
  the wedding makes them married (companion/life/wedding.py). The user can still set any step on the Character page,
  or move it back, and say when a step happened (`set_date`): the app only knows the day it heard.

Each step is an anniversary (companion/life/occasions.py) and a line in the scrapbook (companion/life/scrapbook.py).
Odds show under Hidden values ("Why it went this way"). No model decides anything: the model only puts it in words.
"""
import json
import random
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache

from companion import consequences
from companion.clock import parse, stamp, zone
from companion.database import identifier, many, optional
from companion.errors import require
from companion.life import own_plans, world_drama
from companion.world import catalog

ACTIVE = True
# Asks and confessions as first texts; off in most tests (tests/conftest.py).
FIRST_TEXTS = True
DEFAULT_PACE = 2
USER = 'user'
# An ask still open after this many days lapses: the user let it pass, which counts as not yet.
OPEN_DAYS = 3
# After "not yet" (or no answer) they wait this long before bringing it up again, by pace (slow, true to life, fast);
# after no, much longer.
WAIT_AFTER = (60, 35, 21)
NO_HOLD = 180
# When they bring it up, once the engine has picked how soon: days from the day it was decided.
WHEN = ((1, 7), (14, 35), (45, 75))
# A friend falling for the user: a seeded check once a month, only once they are this close and have known the user
# this long; never again within a year of a confession.
FALL_CLOSENESS = 4
FALL_AFTER = 60
FALL_HOLD = 365
# How long things stay awkward after the user says they only see a friend as a friend.
AWKWARD_DAYS = 5
# How long the chat context keeps a step just reached, or an answer just given.
FRESH = timedelta(hours=12)
# A friendship the app started, while closeness is still "Just met" or "Getting to know each other" (`not_yet`): what
# the chat context and the Character page say instead of "You are friends" and "Friends for 1 day".
EARLY_LINES = ('You have only just met the user: you are not friends yet, just two people starting to talk.',
               'You are getting to know the user and may become friends, but you are not friends yet.')
EARLY_TEXT = ('Just met', 'Getting to know each other')


@dataclass(frozen=True)
class Step:
    key: str
    label: str  # The Character page: "A couple".
    state: str  # Where things stand: "a couple".
    did: str  # What they did: "became a couple".
    topic: str  # What was brought up: "being a couple".
    after: tuple[int, int, int]  # Days at the step before, by pace (slow, true to life, fast).
    closeness: int  # The closeness stage it needs (companion/memory/closeness.py).
    asks: bool  # Brought up by the app now; later features bring up the rest.
    line: str  # The context line while it is the current step.


ROMANCE = (
    Step('dating', 'Dating', 'dating', 'started dating', 'dating', (0, 0, 0), 1, False,
         'You are dating: it is still early, and you are not a couple yet.'),
    # Saved as 'exclusive' since 0.13; read as "A couple" since 1.6.4.
    Step('exclusive', 'A couple', 'a couple', 'became a couple', 'being a couple', (75, 35, 14), 2, True,
         'You are a couple.'),
    Step('love', 'Said I love you', 'in love', 'said "I love you"', 'saying "I love you"', (90, 45, 21), 3, True,
         'You have both said "I love you".'),
    Step('their_people', 'Met their people', 'met their people', 'met each other\'s people', 'meeting your people',
         (90, 45, 21), 3, True,
         'You have agreed it is time the user met your family and friends (if they have not met yet, it is planned).'),
    Step('key', 'A key to their place', 'with a key to their place', 'swapped keys', 'a key to your place',
         (120, 60, 30), 4, True, 'The user has a key to your place. You do not live together.'),
    Step('moving_in', 'Living together', 'living together', 'decided to live together', 'moving in together',
         (240, 120, 60), 4, True, 'You have decided to live together (whether you have moved in yet is said where it '
         'says where you are with the user). You are not engaged.'),
    Step('engaged', 'Engaged', 'engaged', 'got engaged', 'getting engaged', (365, 240, 90), 5, True,
         'You are engaged to be married.'),
    Step('married', 'Married', 'married', 'got married', 'getting married', (365, 270, 120), 5, False,
         'You are married.'),
)
FRIENDSHIP = (
    Step('friends', 'Friends', 'friends', 'became friends', 'being friends', (0, 0, 0), 1, False,
         'You are friends.'),
    Step('best_friends', 'Best friends', 'best friends', 'became best friends', 'being best friends',
         (180, 90, 45), 4, True, 'You are best friends: you have both said so.'),
    Step('trip', 'First trip together', 'best friends with a first trip planned', 'agreed on a first trip together',
         'a first trip together', (120, 60, 30), 4, True,
         'You are best friends, and you have agreed to take a first trip away together sometime. Nothing is booked '
         'yet: when it comes up, talk about where you might go.'),
    Step('wedding_party', 'Stood up at their wedding', 'best friends', 'stood up at a wedding',
         'standing up at a wedding', (365, 365, 365), 5, False, 'You are best friends who have stood up at each '
         "other's wedding."),
)
LADDERS = {'romance': ROMANCE, 'friendship': FRIENDSHIP}
COUPLE_STEP = 'exclusive'
# Reached in any order, each on its own, and what the chat says while one has not happened.
ANY_ORDER = {'love': 'Neither of you has said "I love you" yet.',
             'their_people': 'The user has not met your family and friends yet.',
             'key': "You do not have keys to each other's places."}
# Starting a family (companion/life/parenthood.py): a step beside the romance ladder, from living together on, married
# or not, so it is not one of the ladder's own (not in `state`'s steps, not set with the step picker).
FAMILY_LADDER = 'parenthood'
FAMILY = Step('family', 'Starting a family', 'starting a family', 'decided to start a family', 'starting a family',
              (365, 180, 90), 4, True, '')
# Another child (companion/life/our_child.py): the same side ladder, once a child of theirs has been home a year and a
# half; at most one more.
SIBLING = Step('sibling', 'Another child', 'thinking about another child', 'decided to have another child',
               'having another child', (548, 548, 548), 4, True, '')
# After the user said no twice to a companion who wants children (companion/life/parenthood.py): they ask whether the
# two of them stay as they are or separate (Vanta 2026-10-19). Never reached as a step: the answer settles it.
STAY = Step('stay', 'Staying as you are', 'staying as you are', 'decided to stay as you are',
            'whether the two of you stay as you are or separate', (0, 0, 0), 4, True, '')
SIDE = {FAMILY_LADDER: (FAMILY, SIBLING, STAY)}
CONFESSION = 'confession'
# Being a couple without being exclusive (`open_between`): how they ask then, and the bank's lines that don't fit.
OPEN_COUPLE = ("You want to make things official with the user: you'd like the two of you to be a couple, and you both "
               'stay free to see other people. Ask them, simply and honestly, in your own words, and leave them room to '
               "say they aren't ready.")
ONLY_YOU = re.compile(r"\b(?:exclusive|only|just (?:us|you|me|each|the two)|anyone|anybody|nobody|else|each other'?s?|mine|"
                      r"yours|options|committed)\b", re.IGNORECASE)
HOW = ('start', 'history', 'them', 'you', 'set', 'confession')

# How the companion brings each step up, for the first text (the model writes it; a line from the bank stands in).
REASONS = {
    'exclusive': "You want to make things official with the user: you'd like the two of you to be a couple and only see "
                 'each other. Ask them, simply and honestly, in your own words, and leave them room to say they '
                 "aren't ready.",
    'love': "You've realised you love the user, and you are telling them for the first time. Say it in your own words, "
            "simply. Don't ask them to say it back.",
    'their_people': "You'd like the user to meet your family and friends sometime soon. Ask them in your own words; no "
                    'day or place is set yet.',
    'key': "You'd like to give the user a key to your place. Offer it in your own words.",
    'moving_in': "You'd like the two of you to live together. Ask the user in your own words, simply, and leave them "
                 "room to say they aren't ready. Don't settle whose place or who moves yet.",
    'best_friends': 'The user has become your best friend, and you want them to know. Say so in your own words.',
    'trip': "You'd love to take a first trip away with the user sometime, just the two of you. Suggest it in your own "
            'words; nothing is booked and no dates are set.',
    'family': "You'd like to start a family with the user: you have been thinking about having children together. "
              "Bring it up in your own words, gently, and leave them room to say they aren't ready or don't want "
              "that. Don't settle how or when yet.",
    'sibling': "You'd like to have another child with the user, a brother or sister for {names}. Bring it up in your "
               "own words, gently, and leave them room to say they aren't ready or that one is enough. Don't settle "
               'how or when yet.',
    'stay': "You want children, and the user has told you twice that they don't. Ask them, gently and honestly, in your "
            'own words, whether the two of you should stay together as you are, without children, or separate. Say '
            "you love them; don't blame or pressure them, and leave the choice to them.",
    CONFESSION: "You've fallen for the user, your close friend, and you have decided to tell them. Say it in your own "
                'words, nervous or brave as fits you, and make it easy for them to say they only see you as a friend.',
}

# The user's answer to something the companion brought up. "Not yet" is read first: "not ready" is no no.
NOT_YET = re.compile(r"\b(?:not yet|not ready|too (?:soon|early|fast)|slow (?:down|things down)|take (?:it|things|this) "
                     r"slow|give me (?:some |a little |a bit (?:of |more )?|more )?time|need (?:some |a little |more )?time|"
                     r"maybe (?:later|someday|some day|one day|soon|down the line)|can we wait|wait a (?:bit|while|little)|"
                     r"not right now|let me think|think about it|not just yet|in a while|not sure|unsure|i don'?t know "
                     r"yet)\b", re.IGNORECASE)
NO = re.compile(r"\b(?:no(?! (?:idea|pressure|worries|problem|doubt|matter)\b)(?<!oh no)|nope|nah|i don'?t (?:think so|"
                r"want|feel|see|love you)|i can'?t(?! (?:wait|believe|stop|imagine|help))|(?:absolutely|definitely|of "
                r"course|certainly|obviously|totally) not|not interested|just friends|(?:only |just )?see you as (?:a |just "
                r"a |only a )?friend|only (?:as )?(?:a )?friends?|don'?t feel the same|not (?:in )?that way|i'?m not "
                r"(?:looking|interested|in love)|i'?d rather (?:not|stay friends|keep (?:things|it))|rather we didn'?t|stay "
                r"friends|i'?m seeing someone)\b", re.IGNORECASE)
YES = re.compile(r"\b(?:yes|yess+|yeah|yea|yep|yup|ya|of course|absolutely|definitely|i'?d love (?:that|to|it)|love to|"
                 r"(?:i )?love you too|i love you|me too|you(?:'re| are) mine too|let'?s do (?:it|this)|i'?m in|sure|"
                 r"totally|obviously|why not|ok(?:ay)?|deal|i want that|count me in|i do|feel the same|same here|i'?d like "
                 r"that|i'?m yours|always|really\?? yes)\b", re.IGNORECASE)

# The user bringing a step up themselves. An ask needs a question, or a plain wish ("I want", "let's").
ASKS = re.compile(r"\?|\b(?:wanna|want to|do you want|would you|will you|can we|could we|should we|let'?s|i want|i'?d "
                  r"love|i'?d like|how about|what if we|we should|we could|maybe we|i think we)\b", re.IGNORECASE)
RAISES = {
    'exclusive': re.compile(r"\b(?:be (?:exclusive|official)|make (?:it|this|us|things) official|only (?:see|date) each "
                            r"other|be my (?:boyfriend|girlfriend|partner|significant other|sweetheart)|go steady|be "
                            r"(?:mine|together) properly|stop seeing other people|(?:are|r) we (?:exclusive|official|a "
                            r"couple)|(?:only|just) each other|(?:courting|going steady|together) (?:now|properly)|be "
                            r"a couple)\b", re.IGNORECASE),
    'love': re.compile(r"\b(?:i love you|i'?m in love with you|i am in love with you|i'?ve fallen (?:in love )?(?:for|with) "
                       r"you|love you so much|i love u)\b", re.IGNORECASE),
    'their_people': re.compile(r"\bmeet(?:ing)? (?:your|ur) (?:family|parents|folks|mom|mum|dad|mother|father|friends|"
                               r"people|siblings|brother|sister|crew|circle)\b", re.IGNORECASE),
    'key': re.compile(r"\b(?:(?:a |the |your |my )?(?:spare )?key to (?:your|my|our) (?:place|apartment|flat|house|home|"
                      r"rooms|door)|(?:give|get|have|cut) (?:you|me) a (?:spare )?key|swap keys)\b", re.IGNORECASE),
    'moving_in': re.compile(r"\b(?:move in (?:together|with (?:me|you))|moving in (?:together|with (?:me|you))|live "
                            r"together|living together|(?:get|got|getting|find|found) (?:a|our own|an?) (?:place|flat|"
                            r"apartment|home|house) together|(?:you|we) (?:could|should) move in)\b", re.IGNORECASE),
    'engaged': re.compile(r"\b(?:(?:will|would|wanna|want to|do you want to) (?:you )?marry me|marry me|be my "
                          r"(?:husband|wife|spouse|fianc[ée]e?)|(?:get|getting) engaged|(?:get|getting) married)\b",
                          re.IGNORECASE),
    'best_friends': re.compile(r"\b(?:you'?re|you are|be) my best friend|best friends? (?:forever|now)|bff\b",
                               re.IGNORECASE),
    'family': re.compile(r"\b(?:start(?:ing)? a family|(?:have|having) (?:a baby|a kid|a child|kids|children|babies)"
                         r"(?: together| with (?:you|me))?|try(?:ing)? for a baby|(?:be|become|becoming) parents|"
                         r"adopt(?:ing|ed)? (?:a (?:baby|child|kid)|together)|grow(?:ing)? our family|(?:our|a) (?:own )?"
                         r"(?:baby|kid|child) together|(?:a baby|kids|children) with you)\b", re.IGNORECASE),
    'sibling': re.compile(r"\b(?:(?:have|having|adopt(?:ing)?|try(?:ing)? for) (?:another|a second|one more) "
                          r"(?:baby|kid|child|one)|another (?:baby|kid|child) (?:together|with (?:you|me))|(?:a )?(?:little "
                          r")?(?:brother|sister|sibling) for (?:him|her|them|\w+)|grow(?:ing)? our family again|(?:our|a) "
                          r"second (?:baby|kid|child))\b", re.IGNORECASE),
    'trip': re.compile(r"\b(?:take|go on|plan) a trip (?:together|with me|just us)|(?:go|travel|get) away (?:together|"
                       r"somewhere together|just us)|road ?trip together|(?:a )?(?:weekend|trip) away together\b",
                       re.IGNORECASE),
}
# A statement counts for these without a question: saying it is the step.
SAID_IS_ENOUGH = {'love', 'best_friends'}
# Someone else having a baby ("my sister is having a baby", "Jess and Tom are trying for a baby") isn't the user
# bringing up a family of their own: the words just before say who.
OTHERS = re.compile(r"(?:\b(?!(?:we|you|i)\b)[a-z]+ (?:is|are|was|were|has been|have been|had been|keeps?|kept|started|"
                    r"just|might be|may be|will be|could be)|\b(?!(?:we|you)')[a-z]+'(?:s|re))\s+(?:\w+\s+)?$",
                    re.IGNORECASE)
ABOUT_OTHERS = {'family', 'sibling'}
# The user telling a friend they have feelings for them.
FEELINGS = re.compile(r"\b(?:i (?:have|'?ve got|'?ve had|have had|got) (?:feelings|a crush|a thing) (?:for|on) you|i'?m "
                      r"(?:falling for|into|crushing on|in love with) you|i like you (?:as more than|more than|like that)|"
                      r"(?:go|going) out with me|be more than friends|(?:want|like) to date you|i love you)\b",
                      re.IGNORECASE)
# Being a couple and still free to see others: "yes, but not exclusive", "I don't want to be exclusive, but I do want us".
NOT_ONLY = re.compile(r"(?:\bbut )?\b(?:(?:i |we )?(?:just )?(?:don'?t|do not|needn'?t|would rather not|'?d rather not) (?:want "
                      r"|need |have )?(?:us |it |this )?(?:to )?be|not|without (?:it |us )?(?:being|having to be)) (?:completely |"
                      r"fully |necessarily )?exclusive\b|\b(?:in )?an? open (?:relationship|couple)\b|\b(?:still|keep(?: on)?|free to|"
                      r"both) (?:see|seeing|date|dating) other people\b", re.IGNORECASE)
# Words around a phrase that mean it isn't said now and meant: "if I said I love you", "she said I love you".
NOT_MEANT = re.compile(r"\b(?:if|what if|imagine|pretend|suppose|said|says|say|told|tell|telling|asked|asks|wish|"
                       r"would you ever|when (?:she|he|they))\b[^.!?]*$", re.IGNORECASE)
# ... except the user saying it themselves: "I just wanted to say I love you", "I have to tell you, I love you".
SINCERE = re.compile(r"\bi (?:just |really |finally |have |had )?(?:wanted|want|have|had|need|needed|got|gotta|have been "
                     r"meaning) to (?:say|tell you)(?: (?:it|this|something|that))?\b", re.IGNORECASE)
# Words that name a step, in a later message from the user ("yes to meeting your family") or in the companion's own
# message bringing it up again ("so... would you want to meet my family?"). Only the user's first reply after an ask
# is read as an answer to it whatever it says; a later message counts when it names the step, or when it is a clear
# yes or no right after they brought it up again (Vanta 2026-10-17).
MENTIONS = {
    'exclusive': r"exclusive|official|only (?:see|seeing|date|dating) each other|(?:boy|girl)friend|partner|a couple|"
                 r"going steady|courting|seeing other people",
    'love': r"love you|in love",
    'their_people': r"meet(?:ing)?|(?:your|ur|my) (?:family|parents|folks|people|friends|mum|mom|dad|mother|father|"
                    r"sister|brother)",
    'key': r"(?:spare )?keys?",
    'moving_in': r"move in|moving in|(?:live|living) together|(?:a|our) (?:own )?(?:place|home|flat|apartment) together",
    'engaged': r"marry|married|engaged|propos(?:e|al)|fianc[ée]e?",
    'best_friends': r"best friends?|bff",
    'trip': r"trip|getaway|(?:go|get) away|travel|holiday|vacation",
    'family': r"famil(?:y|ies)|bab(?:y|ies)|kids?|child(?:ren)?|parents?|adopt\w*",
    'sibling': r"another|second|one more|siblings?|brother|sister|bab(?:y|ies)|kids?|child(?:ren)?|famil(?:y|ies)",
    'stay': r"stay\w*|separat\w*|split\w*|break(?:ing)? up|part(?:ing)? ways|together|leav\w*|go(?:ing)? our (?:own|separate) "
            r"ways",
    CONFESSION: r"feel(?:ings|s|ing)?|crush|fall(?:en|ing)? for|more than friends|(?:as|just) (?:a )?friends?|date|dating|"
                r"love you",
}
# A clear answer: the yes, not yet or no comes first, in a short opening ("yes!", "not yet, sorry", "haha sure").
CLEAR_WORDS = 4
# The user's answer to staying as they are or separating: staying is 'yes', separating 'no'. Not wanting to part is
# read first ("I don't want to separate"); a bare yes or no answers neither.
KEEPS_US = re.compile(r"\b(?:i (?:don'?t|do not) want (?:to (?:separate|split|break up|lose you|leave|end (?:this|us|it))|"
                      r"(?:a |to )?(?:separation|breakup))|i'?m not (?:leaving|going anywhere)|not going anywhere|(?:i|we) "
                      r"(?:can'?t|couldn'?t) (?:lose|leave) (?:you|each other|this)|no (?:separating|splitting|breaking up))\b",
                      re.IGNORECASE)
PARTS_US = re.compile(r"\b(?:separat(?:e|ing|ion)|split(?:ting)? up|split|break(?:ing)? up|part(?:ing)? ways|go(?:ing)? "
                      r"(?:our|your|my) (?:own|separate) ways?|end (?:this|it|things|us)|let (?:you|each other) go|we "
                      r"(?:shouldn'?t|can'?t|cannot) (?:stay|be) together|(?:it'?s|its) (?:over|time (?:to|we) (?:part|"
                      r"go))|i'?m leaving|i should (?:go|leave)|you deserve (?:to have|someone who)|find someone who)\b",
                      re.IGNORECASE)
STAYS = re.compile(r"\b(?:stay(?:ing)?(?: (?:as we are|together|with you|the way we are|like this|just us|us))?|let'?s stay|i "
                   r"(?:want|choose|pick) (?:you|us|to stay)|i choose us|(?:you(?:'re| are)|we(?:'re| are)|this is|us is) "
                   r"enough|keep (?:us|what we have|going)|just (?:the two of us|us)|(?:i )?want to be with you|as we are)\b",
                   re.IGNORECASE)


@cache
def bank() -> dict:
    return json.loads((catalog.DATA / 'steps.json').read_text(encoding='utf-8'))


# Settings ------------------------------------------------------------------------------------------------------------

def pace(connection) -> int:
    """The Relationship pace slider (life_settings.steps_pace): 0 only when the user brings it up, 1 slow, 2 true to
    life, 3 fast."""
    row = optional(connection, 'SELECT steps_pace FROM life_settings WHERE id=1')
    return row['steps_pace'] if row and row['steps_pace'] in range(4) else DEFAULT_PACE


def timing(connection) -> int:
    """The pace steps are timed and answered at. Pace 0 ("Only when you bring it up") only keeps them from bringing a
    step up themselves (`plan_next`, `falls`); asked, they answer the way things go true to life, not slowly."""
    return pace(connection) or DEFAULT_PACE


def friends_fall(connection) -> bool:
    row = optional(connection, 'SELECT friends_fall FROM life_settings WHERE id=1')
    return bool(row['friends_fall']) if row else True


def just_friends(connection, companion_id: str) -> bool:
    row = optional(connection, 'SELECT just_friends FROM step_settings WHERE companion_id=?', (companion_id,))
    return bool(row and row['just_friends'])


def drama(connection) -> int:
    return world_drama.level(connection)


def set_only_us(connection, companion_id: str) -> bool | None:
    """What the user set for "Only seeing each other", None while it is the app's."""
    row = optional(connection, 'SELECT only_us FROM step_settings WHERE companion_id=?', (companion_id,))
    return None if row is None or row['only_us'] is None else bool(row['only_us'])


def open_between(connection, companion: dict) -> bool:
    """Whether the user and this companion have both agreed to see other people: the user's own word, else the
    companion's description (companion/life/love_life.py `is_open`)."""
    from companion.life import love_life
    chosen = set_only_us(connection, companion['id'])
    return love_life.is_open(companion['version']['definition']) if chosen is None else not chosen


def only_us(connection, companion: dict, step: str) -> bool:
    """Whether a romance at this step is exclusive: a couple is unless the two agreed otherwise; two people dating are
    only when the user says so."""
    chosen = set_only_us(connection, companion['id'])
    if chosen is not None:
        return chosen
    return index_of('romance', step) >= index_of('romance', COUPLE_STEP) and not open_between(connection, companion)


# The ladder and where a pair is on it -----------------------------------------------------------------------------

def ladder_of(definition: dict) -> str | None:
    relationship = definition.get('relationship')
    return relationship if relationship in LADDERS else None


def step_of(ladder: str, key: str) -> Step | None:
    return next((step for step in LADDERS.get(ladder) or SIDE.get(ladder, ()) if step.key == key), None)


def index_of(ladder: str, key: str) -> int:
    found = LADDERS.get(ladder) or SIDE.get(ladder, ())
    return next((index for index, step in enumerate(found) if step.key == key), -1)


def standing_at(ladder: str, keys: set[str]) -> Step:
    """Where a pair with these steps stands: the furthest one of those that go in order."""
    found = [step for step in LADDERS[ladder] if step.key in keys and not in_any_order(ladder, step.key)]
    return found[-1] if found else LADDERS[ladder][0]


def in_any_order(ladder: str, key: str) -> bool:
    return ladder == 'romance' and key in ANY_ORDER


def brings(ladder: str, key: str) -> list[str]:
    """The steps a pair has once it reaches this one: itself and the ones in order before it. "I love you", their people
    and a key take only having started dating, and are never brought along."""
    keys = [step.key for step in LADDERS[ladder]]
    if in_any_order(ladder, key):
        return [keys[0], key]
    return [item for item in keys[:keys.index(key) + 1] if not in_any_order(ladder, item)]


def left(ladder: str, keys: set[str]) -> list[Step]:
    """The steps of any order still to come. Living together, a key is no longer one."""
    home = index_of('romance', standing_at(ladder, keys).key) >= index_of('romance', 'moving_in')
    return [step for step in LADDERS[ladder] if in_any_order(ladder, step.key) and step.key not in keys
            and not (home and step.key == 'key')]


def following(ladder: str, keys: set[str]) -> Step | None:
    """The step the app brings up next: the usual order, with the ones already reached left out. An engaged or married
    pair is only asked about what goes in order."""
    ladder_steps, current = LADDERS[ladder], standing_at(ladder, keys)
    ahead = [step for step in ladder_steps[index_of(ladder, current.key) + 1:] if not in_any_order(ladder, step.key)]
    if ladder == 'romance' and current.key not in ('dating', 'engaged', 'married') and (rest := left(ladder, keys)):
        return rest[0]
    return ahead[0] if ahead else None


def local_today(companion: dict, now) -> date:
    return now.astimezone(zone(companion['version']['timezone'])).date()


def reached(connection, timeline_id: str, ladder: str, other: str = USER) -> list[dict]:
    """The steps reached on this ladder and not taken back, lowest first, one row per step."""
    rows = many(connection, 'SELECT * FROM relationship_steps WHERE timeline_id=? AND other=? AND ladder=? AND '
                'undone_at IS NULL ORDER BY reached_on, created_at', (timeline_id, other, ladder))
    found = {}
    for row in rows:
        found.setdefault(row['step'], row)
    return sorted(found.values(), key=lambda row: index_of(ladder, row['step']))


def insert_step(connection, timeline_id: str, ladder: str, key: str, day: date, how: str, timestamp: str,
                ask_id: str | None = None, other: str = USER) -> str:
    step_id = identifier()
    connection.execute('INSERT INTO relationship_steps (id, timeline_id, other, ladder, step, reached_on, how, ask_id, '
                       'created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (step_id, timeline_id, other, ladder, key, day.isoformat(), how, ask_id, timestamp))
    return step_id


# Where an existing pair starts ------------------------------------------------------------------------------------------

HISTORY = {
    'romance': (('married', r'\b(?:married|my (?:husband|wife|spouse)|newlyweds?|wedding anniversary)\b'),
                ('engaged', r'\b(?:engaged|fianc[ée]e?|proposed)\b'),
                ('moving_in', r'\b(?:live together|living together|moved in (?:together|with)|share (?:a|an|our) '
                              r'(?:flat|apartment|place|house|home))\b'),
                ('key', r'\b(?:key to (?:my|your|their|our) place|spare key)\b'),
                ('love', r'\b(?:in love|love each other|said i love you)\b'),
                ('exclusive', r'\b(?:boyfriend|girlfriend|partner|together for|been together|dating for|going steady|'
                              r'official)\b')),
    'friendship': (('best_friends', r'\b(?:best friends?|bff|closest friends?|like (?:siblings|family))\b'),),
}


# Days talked before a pair the app starts out (no history) can start at exclusive on closeness alone.
EXCLUSIVE_AFTER = 14
LONG_BEFORE = re.compile(r"\b(?:years?|months?|ages|since|ago|grew up|childhood|school|college|university|known each "
                         r"other|have known|old friends?|long time)\b", re.IGNORECASE)


# The furthest step a romance the user set weeks in starts at.
TURNED_TOP = 'exclusive'
# A ladder started this many days after the day its first step carries was started late: looked at once more (`mend`).
LATE_START = 2


def turned(connection, companion: dict, ladder: str) -> date | None:
    """The day the user made them a romance after the two had already been talking as something else (a friend who
    did not confess their way there, a mentor, "Something else"), else None. That day is when they got together: not
    the first talk, weeks before."""
    changed = turned_at(connection, companion, ladder)
    if not changed:
        return None
    from companion.life import occasions
    timezone = zone(companion['version']['timezone'])
    day, talked = parse(changed).astimezone(timezone).date(), \
        occasions.first_talk(connection, companion['active_timeline_id'], timezone)
    return day if talked and day > talked else None


def turned_at(connection, companion: dict, ladder: str) -> str | None:
    """When the relationship last changed to a romance from something else, else None."""
    if ladder != 'romance':
        return None
    rows = many(connection, 'SELECT relationship, effective_at FROM character_versions WHERE companion_id=? ORDER BY '
                'number', (companion['id'],))
    if not rows or rows[-1]['relationship'] != ladder:
        return None
    return next((after['effective_at'] for before, after in reversed(list(zip(rows, rows[1:])))
                 if before['relationship'] != ladder and after['relationship'] == ladder), None)


def set_together(connection, companion: dict, ladder: str) -> None:
    """The user made them a romance by hand: that day is remembered like one they talked their way to
    (companion/life/firsts.py), as a couple or as dating by where it starts them. Called once, when the steps are first
    dated to it."""
    from companion.life import firsts
    if changed := turned_at(connection, companion, ladder):
        have = {row['step'] for row in reached(connection, companion['active_timeline_id'], ladder)}
        (firsts.couple if COUPLE_STEP in have else firsts.dating)(connection, companion, changed)


def start(connection, companion: dict, ladder: str, now) -> list[tuple[str, str]]:
    """(step, how) to start an existing pair at, with no question asked: the steps how they know each other says
    ("married for ten years"), or the ones closeness and the days talked so far suggest when those go further ("dating
    for a year" between two who are as close as can be)."""
    from companion.life import occasions
    from companion.memory import closeness
    definition = companion['version']['definition']
    text = f"{definition.get('history_together') or ''}"
    first = LADDERS[ladder][0].key
    known = []
    for key, pattern in HISTORY[ladder]:
        if re.search(pattern, text, re.IGNORECASE) and not re.search(r'\b(?:not|never|no longer|used to be|ex)\b[^.]*'
                                                                         + pattern[2:], text, re.IGNORECASE):
            known = [(step.key, 'history') for step in LADDERS[ladder][:index_of(ladder, key) + 1]]
            break
    level = closeness.state(connection, companion, now)['level']
    timezone = zone(companion['version']['timezone'])
    talked = occasions.first_talk(connection, companion['active_timeline_id'], timezone)
    days = (local_today(companion, now) - talked).days if talked else 0
    head = int(definition.get('starting_closeness') or 1)
    found = [first]
    if ladder == 'romance':
        # A brand-new romance seeded at "Comfortable" is still dating: exclusive takes a couple of weeks, or more
        # closeness to start with.
        if level >= 3 and (days >= EXCLUSIVE_AFTER or head >= 4):
            found.append('exclusive')
        if level >= 4 and (days >= 30 or head >= 4):
            found.append('love')
        if level >= 5 and (days >= 90 or head >= 5):
            found.append('their_people')
    elif level >= 5 and (days >= 90 or head >= 5):
        found.append('best_friends')
    if known and len(found) > len(known):  # Still from way back: no date of their own.
        return [(key, 'history') for key in found]
    if not known and turned(connection, companion, ladder):
        # Something else for weeks, a romance since the user said so: they got together that day. However close they
        # already are, the app can't know that "I love you" was said, so it starts them no further than a couple.
        return [(key, 'set') for key in found[:index_of(ladder, TURNED_TOP) + 1]]
    # They knew each other long before the first talk ("close since school"): the day they got together is not the
    # first talk, so it gets no date of its own ("Best friends", not "Friends for 1 day"). "Matched on Matchlight" is not.
    return known or [(key, 'history' if LONG_BEFORE.search(text) else 'start') for key in found]


def ensure(connection, companion: dict, now) -> str | None:
    """The pair's ladder, starting it where the app picks when it has no steps yet."""
    ladder = ladder_of(companion['version']['definition'])
    if ladder is None or not companion.get('active_timeline_id'):
        return ladder
    timeline_id = companion['active_timeline_id']
    if rows := reached(connection, timeline_id, ladder):
        mend(connection, companion, ladder, rows)
        return ladder
    day, found = start_day(connection, companion, ladder, now), start(connection, companion, ladder, now)
    for key, how in found:
        insert_step(connection, timeline_id, ladder, key, day, how, stamp(now))
    if any(how == 'set' for _, how in found):
        set_together(connection, companion, ladder)
    return ladder


def start_day(connection, companion: dict, ladder: str, now) -> date:
    """The day a pair the app starts out got to where they are: the day the user made them a romance weeks in, else
    their first talk, else today."""
    from companion.life import occasions
    return turned(connection, companion, ladder) or occasions.first_talk(
        connection, companion['active_timeline_id'], zone(companion['version']['timezone'])) or local_today(companion, now)


def mend(connection, companion: dict, ladder: str, rows: list[dict]) -> None:
    """A romance the user set weeks in, started before the app knew better (1.6.0 and earlier): its steps were dated
    to the first talk as "where the app started you" ("Together 6 weeks" the day after they got together, a tester's
    report). Those move to the day it became a romance, once."""
    first = rows[0]
    if first['how'] != 'start' or (parse(first['created_at']).date() - date.fromisoformat(first['reached_on'])).days \
            < LATE_START:
        return
    day = turned(connection, companion, ladder)
    if not day:
        return
    timezone, moved = zone(companion['version']['timezone']), 0
    for row in rows:
        if row['how'] == 'start' and date.fromisoformat(row['reached_on']) < day <= \
                parse(row['created_at']).astimezone(timezone).date():
            moved += connection.execute("UPDATE relationship_steps SET reached_on=?, how='set' WHERE id=?",
                                        (day.isoformat(), row['id'])).rowcount
    if moved:
        set_together(connection, companion, ladder)


def state(connection, companion: dict, now, write: bool = True) -> dict | None:
    """Where the pair stands: {ladder, step, next, steps (reached, with dates), since, line}. None without a ladder.
    `write` starts a pair that has no steps yet (reads from a read-only connection pass False and see the start the
    app would pick)."""
    ladder = ensure(connection, companion, now) if write else ladder_of(companion['version']['definition'])
    if ladder is None:
        return None
    rows = reached(connection, companion['active_timeline_id'], ladder)
    if not rows:
        day = start_day(connection, companion, ladder, now) if turned(connection, companion, ladder) else \
            local_today(companion, now)
        rows = [{'step': key, 'reached_on': day.isoformat(), 'how': how, 'id': None, 'ask_id': None}
                for key, how in start(connection, companion, ladder, now)]
    keys = {row['step'] for row in rows}
    current, coming = standing_at(ladder, keys), following(ladder, keys)
    since = rows[0]['reached_on']
    today = local_today(companion, now)
    early = not_yet(connection, companion, ladder, current, rows, now)
    label = EARLY_TEXT[early - 1] if early else current.label
    return {'ladder': ladder, 'step': current.key, 'label': label, 'next': coming.key if coming else None,
            'next_label': coming.label if coming else None, 'since': since,
            'only_us': ladder == 'romance' and only_us(connection, companion, current.key),
            'steps': [{'step': row['step'], 'label': step_of(ladder, row['step']).label, 'on': row['reached_on'],
                       'how': row['how']} for row in rows],
            'text': met_text(since, today) if early else plain_text(ladder, current, rows, today), 'not_yet': early,
            'ladder_steps': [{'step': step.key, 'label': label if step is current else step.label}
                             for step in LADDERS[ladder] if not in_any_order(ladder, step.key)],
            'any_order': [{'step': step.key, 'label': step.label} for step in left(ladder, keys)]}


def not_yet(connection, companion: dict, ladder: str, current: Step, rows: list[dict], now) -> int | None:
    """The closeness stage (1 or 2) while a friendship the app started is not a friendship yet, else None: someone the
    user has only just met, or is getting to know, is not a friend from day one. One from how they know each other, or
    set by the user, is."""
    if ladder != 'friendship' or current.key != 'friends' or rows[0]['how'] != 'start':
        return None
    from companion.memory import closeness
    level = closeness.state(connection, companion, now)['level']
    return level if level < 3 else None


def exclusive(connection, companion: dict, now) -> bool:
    """Whether the user and this companion only see each other: from then on, on a real life or more drama, finding out
    the user is seeing someone else opens a rough patch (Vanta's decision "Exclusive minds"). Not once they have broken
    up (companion/life/breakups.py)."""
    if apart(connection, companion) == 'ended':
        return False
    found = state(connection, companion, now, write=False)
    return bool(found and found['only_us'])


def couple(connection, companion: dict, now) -> bool:
    """Whether the user and this companion are a couple or further along, exclusive or not, and have not broken up."""
    if apart(connection, companion) == 'ended':
        return False
    found = state(connection, companion, now, write=False)
    return bool(found and found['ladder'] == 'romance' and
                index_of('romance', found['step']) >= index_of('romance', COUPLE_STEP))


def apart(connection, companion: dict) -> str | None:
    """'break' or 'ended' while the pair is apart (companion/life/breakups.py, which reads this module)."""
    from companion.life import breakups
    return breakups.apart(connection, companion)


# Plain words ------------------------------------------------------------------------------------------------------------

def span_text(days: int) -> str:
    """'3 days', '2 weeks', '8 months', 'a year', '2 years and 3 months'."""
    if days < 14:
        return f"{max(days, 1)} day{'s' if max(days, 1) != 1 else ''}"
    if days < 60:
        return f'{days // 7} weeks'
    months = round(days / 30.44)
    if months < 12:
        return f'{months} months'
    years, rest = divmod(months, 12)
    whole = 'a year' if years == 1 else f'{years} years'
    return f"{whole} and {rest} month{'s' if rest != 1 else ''}" if rest else whole


def plain_text(ladder: str, current: Step, rows: list[dict], today: date) -> str:
    """'Together 8 months, living together', 'Together 8 months, in love', 'Dating for 3 weeks', 'Friends for 2 years,
    best friends', 'Married'."""
    first = rows[0]
    known = first['how'] != 'history'
    span = span_text((today - date.fromisoformat(first['reached_on'])).days) if known else ''
    if ladder == 'romance':
        early = index_of(ladder, current.key) <= index_of(ladder, COUPLE_STEP)
        love = ', in love' if early and any(row['step'] == 'love' for row in rows) else ''
        if current.key == 'dating':
            return (f'Dating for {span}' if span else 'Dating') + love
        if early:
            return (f'Together {span}' if span else 'A couple') + love
        return f'Together {span}, {current.state}' if span else current.state.capitalize()
    if current.key == 'friends':
        return f'Friends for {span}' if span else 'Friends'
    return f'Friends for {span}, {current.state}' if span else current.state.capitalize()


def met_text(since: str, today: date) -> str:
    """'Met today', 'Met 1 day ago', 'Met 12 days ago': before they are friends, beside the stage the picker shows."""
    days = (today - date.fromisoformat(since)).days
    return 'Met today' if days <= 0 else f"Met {days} day{'s' if days != 1 else ''} ago"


def long_date(day: str) -> str:
    found = date.fromisoformat(day)
    return f'{found.day} {found:%B %Y}'


# A group chat has no 'where' section for the moving-in line to point at (E2E v0.13 N2): there it says how things are.
WHERE_SAID = ('You have decided to live together (whether you have moved in yet is said where it says where you are '
              'with the user).')


def context_line(found: dict, others: tuple[str, str] = ('alone', ''), home: str = '') -> str:
    """Where things stand, for the chat context: the step, how long, and what has not happened yet. `others` is what
    they know of the user's other romances (`others_known`); `home`, in a group chat, whether they live together yet
    (`group_home`)."""
    step = step_of(found['ladder'], found['step'])
    if found.get('not_yet'):
        return (f"- {EARLY_LINES[found['not_yet'] - 1]} Keep to where things stand: do not act further along than "
                'this.')
    line = romance_line(found, *others) if found['ladder'] == 'romance' else step.line
    if home:
        line = line.replace(WHERE_SAID, home)
    whose = 'Dating' if step.key == 'dating' else 'Together' if found['ladder'] == 'romance' else 'Friends'
    dated = [item for item in found['steps'] if item['how'] != 'history']
    since = f" {whose} since {long_date(found['since'])}." if dated and dated[0]['step'] == found['steps'][0]['step'] else ''
    latest = max(reversed(found['steps']), key=lambda item: item['on'])  # Of two on one day, the further one.
    if len(found['steps']) > 1 and latest['how'] not in ('history', 'start'):
        since += f" You {step_of(found['ladder'], latest['step']).did} on {long_date(latest['on'])}."
    return (f'- {line}{since} Keep to where things stand: do not act further along than this, and do not bring up '
            'a next step yourself unless a line here says you do.')


# The user's other romances (E2E v0.13 N2, Vanta: "It should be more granular"): the user can date several companions
# at once, so "you only see each other" is said only when it is true. What each companion knows of the others comes
# from what the app already decided: they live under one roof, the companion's own open relationship, the others were
# already there when the app started the pair out exclusive, the "Exclusive minds" roll (rough_patches.seeing_someone)
# found them out, or an easy life, where nobody minds. Otherwise they don't know yet: "as far as you know".
ONLY_EACH_OTHER = {'alone': 'you only see each other', 'unknown': 'as far as you know, the user sees only you'}
WHAT_YOU_ARE = 'If the user asks what you are, say so plainly.'


def romance_line(found: dict, kind: str, sentence: str) -> str:
    """Where a romance stands, in words: the step in order, whether they only see each other, then what has happened of
    "I love you", their people and a key, and what has not. An engaged or married pair is told only what has not
    changed since: the rest goes without saying."""
    step, have = step_of('romance', found['step']), {item['step'] for item in found['steps']}
    only = ONLY_EACH_OTHER.get(kind, '') if found['only_us'] else ''
    parts = [step.line]
    if step.key == COUPLE_STEP:
        parts = [f'You are a couple, and {only}.' if only else step.line, WHAT_YOU_ARE]
    elif step.key == 'dating' and only:
        parts.append(f'You have agreed to be exclusive: {only}.')
    parts.append(sentence)
    if step.key in ('dating', COUPLE_STEP, 'moving_in'):
        coming = {item.key for item in left('romance', have)}
        parts += [step_of('romance', key).line for key in ANY_ORDER if key in have and not
                  (key == 'key' and step.key == 'moving_in')]
        # A key is worth a word only once the others have happened.
        parts += [ANY_ORDER[key] for key in ANY_ORDER if key in coming and (key != 'key' or len(coming) == 1)]
    return ' '.join(part for part in parts if part)


KNOWN = {
    'home': '{names} also {live} with you and the user: the user is with {names} too, and you all know it.',
    'open': 'Your relationship with the user is open: the user is also seeing {names}, and you know.',
    'before': 'The user was already seeing {names} when you two became a couple; you have known all along and are '
              'fine with it.',
    'easy': 'The user is also seeing {names}; you know, and it does not bother you.',
    'hurt': 'You found out on {on} that the user is also seeing {names}, and it hurts.',
    'settled': 'You found out on {on} that the user is also seeing {names}; you have come to terms with it.',
}


# Their own open relationship with no other romance of the user's here: never "you only see each other".
OPEN_ALONE = 'Your relationship with the user is open: you both may see other people.'


def other_romances(connection, companion: dict, now, since: str = '') -> list[dict]:
    """The user's other romance companions made at or after `since` (an ex is not someone the user is seeing)."""
    from companion.characters import by_id
    result = []
    for row in many(connection, 'SELECT id FROM companions WHERE id<>? AND created_at>=? ORDER BY created_at',
                    (companion['id'], since)):
        other = by_id(connection, row['id'])
        found = state(connection, other, now, write=False) if other else None
        if found and found['ladder'] == 'romance' and apart(connection, other) != 'ended':
            result.append(other)
    return result


def how_known(connection, companion: dict, other: dict, now) -> tuple[str, str]:
    """(kind, day) for what this companion knows of the user seeing `other`: a KNOWN key, or 'unknown'."""
    from companion.life import moving_in, rough_patches
    home, theirs = moving_in.living(connection, companion), moving_in.living(connection, other)
    if home and theirs and home['city_id'] == theirs['city_id']:
        return 'home', ''
    if open_between(connection, companion):
        return 'open', ''
    row = optional(connection, 'SELECT * FROM rough_patches WHERE subject=?', (f"seeing:{companion['id']}:{other['id']}",))
    if row:
        lvl = rough_patches.level(connection)
        hurt = rough_patches.still_open(connection, row, lvl, now, companion)
        return ('hurt' if hurt else 'settled'), row['started_on']
    if rough_patches.level(connection) < 2:
        return 'easy', ''
    since = rough_patches.known_since(connection, companion, now)
    return ('before', '') if since and other['created_at'] < since else ('unknown', '')


def others_known(connection, companion: dict, found: dict, now) -> tuple[str, str]:
    """('alone' | 'unknown' | 'known', the sentence saying who they know about) for a couple, or two who are exclusive."""
    if found['ladder'] != 'romance' or (found['step'] == 'dating' and not found['only_us']):
        return 'alone', ''
    others = other_romances(connection, companion, now)
    if not others:
        return ('known', OPEN_ALONE) if open_between(connection, companion) else ('alone', '')
    groups: dict[tuple[str, str], list[str]] = {}
    for other in others:
        groups.setdefault(how_known(connection, companion, other, now), []).append(
            other['version']['definition']['name'].split()[0])
    sentences = [KNOWN[kind].format(names=names_text(names), on=long_date(day) if day else '',
                                    live='live' if len(names) > 1 else 'lives')
                 for (kind, day), names in groups.items() if kind != 'unknown']
    return ('known', ' '.join(sentences)) if sentences else ('unknown', '')


def names_text(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


# The companion brings up the next step ----------------------------------------------------------------------------------

def facts(connection, companion: dict, found: dict, step: Step, now) -> dict:
    """What the engine reads: the pace, how close they are against what the step needs, days short of its time, their
    description, their personality sliders and their mood lately."""
    from companion.memory import closeness, pairs
    from companion.world import personality
    definition = companion['version']['definition']
    level = closeness.state(connection, companion, now)['level']
    today = local_today(companion, now)
    held = (today - date.fromisoformat(max(item['on'] for item in found['steps']))).days  # Since the latest step.
    wanted = step.after[timing(connection) - 1]
    levels = personality.levels_of(definition.get('personality_sliders') or {})
    return {'pace': timing(connection), 'closeness': level, 'closeness_over': level - step.closeness,
            'short_days': max(wanted - held, 0), 'days': held, 'drama': drama(connection),
            'social': levels.get('social', 1), 'warmth': levels.get('warmth', 1),
            'mood': consequences.total(connection, companion['active_timeline_id'],
                                       pairs.companion_key(companion['id']), 'mood', today.isoformat()),
            'sheet': {group for group in consequences.WORDS if consequences.sheet_has(definition, group)}}


def names(companion: dict, topic: str) -> dict:
    """Names for the odds labels the user reads: "meeting your people" (the companion's words) is "their people"."""
    return {'name': companion['version']['definition']['name'].split()[0],
            'step': re.sub(r'\byour\b', 'their', topic), 'a': 'someone', 'b': ''}


def decide(connection, companion: dict, choice: str, subject: str, found_facts: dict, topic: str, now) -> dict:
    labels = names(companion, topic)
    table = consequences.tables()[choice]
    return consequences.decide(connection, timeline_id=companion['active_timeline_id'], choice=choice, subject=subject,
                               facts=found_facts, names=labels,
                               labels=[option['label'].format(**labels) for option in table['options']],
                               day=local_today(companion, now).isoformat(), timestamp=stamp(now))


def asks(connection, timeline_id: str, statuses: tuple[str, ...], other: str = USER) -> list[dict]:
    marks = ','.join('?' * len(statuses))
    return many(connection, f'SELECT * FROM step_asks WHERE timeline_id=? AND other=? AND status IN ({marks}) '
                'ORDER BY created_at', (timeline_id, other, *statuses))


def waiting(connection, timeline_id: str, step: str, today: date) -> bool:
    """Whether the last answer about this step still holds: a no for half a year, not yet for some weeks."""
    last = optional(connection, "SELECT status, settled_at FROM step_asks WHERE timeline_id=? AND other=? AND step=? "
                    "AND status IN ('no', 'not_yet', 'lapsed') ORDER BY settled_at DESC LIMIT 1",
                    (timeline_id, USER, step))
    if not last or not last['settled_at']:
        return False
    days = NO_HOLD if last['status'] == 'no' else WAIT_AFTER[timing(connection) - 1]
    return (today - parse(last['settled_at']).date()).days < days


def advance(connection, companion: dict, now) -> None:
    """Once a day: start a pair with no steps, let a stale ask lapse, plan when the next step comes up, and now and then
    let a close friend fall for the user. Cheap: no model."""
    if not ACTIVE or not companion.get('active_timeline_id'):
        return
    found = state(connection, companion, now)
    if found is None:
        return
    lapse(connection, companion, now)
    falls(connection, companion, found, now)
    plan_next(connection, companion, found, now)
    from companion.life import parenthood  # Imported here: parenthood reads this module.
    parenthood.settle(connection, companion, now)
    parenthood.plan(connection, companion, found, now)


def lapse(connection, companion: dict, now) -> None:
    """An ask left unanswered for a few days lapses (not yet); a planned one the pair has moved past is dropped."""
    found = state(connection, companion, now, write=False)
    for row in asks(connection, companion['active_timeline_id'], ('open', 'planned')):
        if row['status'] == 'open' and now - parse(row['created_at']) >= timedelta(days=OPEN_DAYS):
            connection.execute("UPDATE step_asks SET status='lapsed', settled_at=? WHERE id=?", (stamp(now), row['id']))
        elif row['status'] == 'planned' and not still_due(connection, companion, found, row,
                                                          local_today(companion, now)):
            connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (stamp(now), row['id']))


def plan_next(connection, companion: dict, found: dict, now) -> dict | None:
    """Once the next step's time has come and they are close enough, the engine decides how soon they bring it up."""
    timeline_id = companion['active_timeline_id']
    step = step_of(found['ladder'], found['next']) if found['next'] else None
    if not step or not step.asks or not pace(connection) or asks(connection, timeline_id, ('planned', 'open')):
        return None
    if apart(connection, companion):
        return None  # Not while on a break or broken up (companion/life/breakups.py).
    today = local_today(companion, now)
    found_facts = facts(connection, companion, found, step, now)
    if found_facts['short_days'] or found_facts['closeness_over'] < 0 or waiting(connection, timeline_id, step.key, today):
        return None
    if found['ladder'] == 'friendship' and found['step'] == 'friends' and step.key != 'best_friends':
        return None
    turn = 1 + len(many(connection, 'SELECT id FROM step_asks WHERE timeline_id=? AND other=? AND step=? AND side=?',
                        (timeline_id, USER, step.key, 'them')))
    outcome = decide(connection, companion, 'steps:when', f'steps:{timeline_id}:{USER}:{step.key}:{turn}',
                     found_facts, step.topic, now)
    low, high = WHEN[outcome['picked']]
    offset = random.Random(f"{timeline_id}:{step.key}:{turn}:when").randint(low, high)
    return insert_ask(connection, timeline_id, found['ladder'], step.key, 'them', 'planned', stamp(now),
                      due_on=today + timedelta(days=offset), consequence_id=outcome['id'], turn=turn)


def insert_ask(connection, timeline_id: str, ladder: str, step: str, side: str, status: str, timestamp: str,
               due_on: date | None = None, message_id: str | None = None, consequence_id: str | None = None,
               turn: int = 1) -> dict:
    ask_id = identifier()
    connection.execute('INSERT INTO step_asks (id, timeline_id, other, ladder, step, side, status, due_on, message_id, '
                       'consequence_id, round, created_at, settled_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                       (ask_id, timeline_id, USER, ladder, step, side, status, due_on.isoformat() if due_on else None,
                        message_id, consequence_id, turn, timestamp,
                        timestamp if status in ('yes', 'not_yet', 'no') else None))
    return optional(connection, 'SELECT * FROM step_asks WHERE id=?', (ask_id,))


def falls(connection, companion: dict, found: dict, now) -> dict | None:
    """Once a month the engine decides whether a close friend falls for the user."""
    if found['ladder'] != 'friendship' or not pace(connection) or not may_fall(connection, companion, now):
        return None  # At pace 0 they never bring anything up themselves, a confession included.
    timeline_id = companion['active_timeline_id']
    today = local_today(companion, now)
    # A month is a 30-day window starting on a day seeded by the timeline, so a month the app is opened at all counts.
    window = (today.toordinal() + random.Random(f'falls-day:{timeline_id}').randrange(30)) // 30
    subject = f'steps:{timeline_id}:{USER}:falls:{window}'
    if consequences.recorded(connection, subject, 'steps:falls'):
        return None
    if asks(connection, timeline_id, ('open',)) or any(row['step'] == CONFESSION for row in asks(
            connection, timeline_id, ('planned',))):
        return None
    last = optional(connection, 'SELECT created_at FROM step_asks WHERE timeline_id=? AND step=? ORDER BY created_at '
                    'DESC LIMIT 1', (timeline_id, CONFESSION))
    if last and (today - parse(last['created_at']).date()).days < FALL_HOLD:
        return None
    from companion.memory import closeness
    level = closeness.state(connection, companion, now)['level']
    known = (today - date.fromisoformat(found['since'])).days
    if level < FALL_CLOSENESS or known < FALL_AFTER:
        return None
    outcome = decide(connection, companion, 'steps:falls', subject,
                     {'drama': drama(connection), 'closeness': level, 'months': known // 30}, 'falling for you', now)
    if outcome['picked'] != 1:
        return None
    offset = random.Random(f'{subject}:confess').randint(2, 12)
    for row in asks(connection, timeline_id, ('planned',)):  # A smaller step can wait.
        connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (stamp(now), row['id']))
    return insert_ask(connection, timeline_id, 'friendship', CONFESSION, 'them', 'planned', stamp(now),
                      due_on=today + timedelta(days=offset), consequence_id=outcome['id'])


def may_fall(connection, companion: dict, now) -> bool:
    """A friend may fall for the user: the switch is on, the lock is off, they are an adult who could be drawn to the
    user (their adult side's orientation and the persona's gender, when both are known)."""
    from companion.world import intimacy
    definition = companion['version']['definition']
    if not friends_fall(connection) or just_friends(connection, companion['id']) or intimacy.reads_as_minor(definition):
        return False
    return drawn_to_user(connection, companion)


def drawn_to_user(connection, companion: dict) -> bool:
    from companion.world import intimacy, looks
    found = intimacy.for_companion(connection, companion['id'], companion['version']['definition']) or {}
    orientation = found.get('orientation') or ''
    persona = optional(connection, 'SELECT gender FROM persona LIMIT 1')
    theirs = {'she/her': 'woman', 'he/him': 'man'}.get(looks.pronouns_of(companion['version']['definition']))
    yours = (persona or {}).get('gender') or ''
    if orientation in ('', 'bisexual', 'pansexual', 'queer', 'asexual') or yours not in ('woman', 'man') or not theirs:
        return True
    same = yours == theirs
    return same if orientation in ('gay', 'lesbian') else not same


# First texts (companion/life/openers.py) ------------------------------------------------------------------------------

SETTLES = ('next_step',)


def ask_due(connection, companion: dict, now) -> list:
    """A step they planned to bring up, once its day has come and they are not low (they wait out a bad spell)."""
    from companion.life.openers import Trigger
    from companion.memory import pairs
    if not ACTIVE or not FIRST_TEXTS or not companion.get('active_timeline_id'):
        return []
    timeline_id = companion['active_timeline_id']
    today = local_today(companion, now)
    found = state(connection, companion, now, write=False)
    result = []
    for row in asks(connection, timeline_id, ('planned',)):
        if row['step'] == 'engaged':
            continue  # They propose in person, on an evening out (companion/life/wedding.py).
        if not row['due_on'] or row['due_on'] > today.isoformat():
            continue
        if not still_due(connection, companion, found, row, today):
            continue  # Moved on meanwhile; the daily check drops it (`lapse`).
        if row['ladder'] == FAMILY_LADDER and parenthood_quiet(connection):
            continue  # Waits: not brought up with the adult side on (companion/life/parenthood.py).
        if consequences.total(connection, timeline_id, pairs.companion_key(companion['id']), 'mood', today.isoformat()) < 0:
            continue
        lines = lines_for(connection, companion, row['step'])
        template = random.Random(f"{row['id']}:line").choice(lines) if lines else None
        result.append(Trigger(f"step-ask:{row['id']}", 'next_step', reason_for(connection, companion, row['step']),
                              template, (row['id'],)))
    return result


def lines_for(connection, companion: dict, step: str) -> list[str] | None:
    """The bank's lines for a step; staying or separating is only ever written by the model."""
    lines = bank().get(step)
    if step == COUPLE_STEP and open_between(connection, companion):
        return [line for line in lines if not ONLY_YOU.search(line)]
    return lines


def reason_for(connection, companion: dict, step: str) -> str:
    """How they bring the step up; moving in while the user lives with another of their partners names who lives there
    (companion/life/moving_in.py)."""
    if step == 'moving_in':
        from companion.life import moving_in  # Imported here: moving_in reads this module.
        return moving_in.ask_reason(connection, companion) or REASONS[step]
    if step == COUPLE_STEP and open_between(connection, companion):
        return OPEN_COUPLE
    if step == SIBLING.key:
        from companion.life import parenthood  # Imported here: parenthood reads this module.
        return REASONS[step].format(names=parenthood.children_names(connection, companion))
    return REASONS[step]


def still_due(connection, companion: dict, found: dict | None, row: dict, today: date | None = None) -> bool:
    """Whether a planned ask still holds: the next step on the ladder, or starting a family while it can come up."""
    if row['ladder'] == FAMILY_LADDER:
        from companion.life import parenthood
        return parenthood.still_due(connection, companion, found, row['step'], today)
    return still_next(found, row)


def parenthood_quiet(connection) -> bool:
    from companion.life import parenthood
    return parenthood.quiet(connection)


def still_next(found: dict | None, row: dict) -> bool:
    if found is None:
        return False
    if row['step'] == CONFESSION:
        return found['ladder'] == 'friendship'
    return found['ladder'] == row['ladder'] and found['next'] == row['step']


def settle(connection, companion: dict, message: dict, trigger, timestamp: str) -> None:
    """The first text that brought the step up went out: the ask is open for the user's answer."""
    connection.execute("UPDATE step_asks SET status='open', message_id=?, created_at=? WHERE id=? AND status='planned'",
                       (message['id'], timestamp, trigger.sources[0]))


# Reading the chat ----------------------------------------------------------------------------------------------------------

def plain(text: str) -> str:
    return own_plans.QUOTED.sub(' ', own_plans.ACTIONS.sub(' ', text)).replace('’', "'")


def stay_answer(text: str) -> str | None:
    """'yes' (staying as they are) or 'no' (separating) when a message answers which, else None."""
    text = plain(text)
    if KEEPS_US.search(text):
        return 'yes'
    if PARTS_US.search(text):
        return 'no'
    return 'yes' if STAYS.search(text) else None


def answer(text: str) -> str | None:
    """'yes', 'not_yet' or 'no' when a message plainly answers something brought up, else None."""
    text = plain(text)
    if NOT_YET.search(text):
        return 'not_yet'
    if NO.search(text):
        return 'no'
    return 'yes' if YES.search(text) else None


def reader_of(step: str):
    """How an answer to this step is read. To being a couple, "not exclusive" is about seeing others, not a no: what is
    left of the message says yes or it does not."""
    if step == STAY.key:
        return stay_answer
    if step != COUPLE_STEP:
        return answer
    return lambda text: 'yes' if not_only(text) and answer(NOT_ONLY.sub(' ', plain(text))) == 'yes' else answer(text)


def not_only(text: str) -> bool:
    return bool(NOT_ONLY.search(plain(text)))


def answer_to(connection, row: dict, message: dict) -> str | None:
    """The user's answer to something the companion brought up, else None. Their first reply after it (the messages
    before the companion writes again) is read as an answer, as is bringing the same step up themselves ("can we be
    exclusive?" to "can we be exclusive?"). A later message counts only when it plainly answers: it names the step, or
    it is a clear yes or no right after the companion brought it up again. So a "lol ok" about something else days
    later is not a yes."""
    text = message['text']
    reader = reader_of(row['step'])
    said = reader(text) or ('yes' if said_itself(row['step'], text) else None)
    if said is None:
        return None
    asked = ask_seq(connection, row, message)
    if names_step(row['step'], text) or first_turn(connection, message, asked):
        return said
    again = last_word(connection, message)
    if again and again['seq'] > asked and names_step(row['step'], again['text']) and \
            first_turn(connection, message, again['seq']):
        return clear(text, reader)
    return None


def said_itself(step: str, text: str) -> bool:
    """The user brings up the very step that is waiting for their answer, which says yes to it."""
    if step == CONFESSION:
        return confessed(text)
    return step in RAISES and raised(text, [step]) == step


def names_step(step: str, text: str) -> bool:
    return bool(step in MENTIONS and re.search(rf"\b(?:{MENTIONS[step]})\b", plain(text), re.IGNORECASE))


def clear(text: str, reader=answer) -> str | None:
    """'yes', 'not_yet' or 'no' when the message opens with it ("yes!", "not yet, sorry"), else None."""
    opening = re.split(r"[.!?,;:\n]|\s[-–—]\s", plain(text).strip(), maxsplit=1)[0]
    return reader(opening) if len(opening.split()) <= CLEAR_WORDS else None


def ask_seq(connection, row: dict, message: dict) -> int:
    """Where the ask sits in the chat: its first text, or (a copy on a branch without it) the last message before."""
    found = optional(connection, 'SELECT seq FROM messages WHERE timeline_id=? AND (id=? OR origin_id=?)',
                     (message['timeline_id'], row['message_id'] or '', row['message_id'] or ''))
    if found is None:
        found = optional(connection, 'SELECT MAX(seq) AS seq FROM messages WHERE timeline_id=? AND created_at<=? AND '
                         'id<>?', (message['timeline_id'], row['created_at'], message['id']))
    return (found or {}).get('seq') or 0


def first_turn(connection, message: dict, after: int) -> bool:
    """Whether the message is among the user's first after `after`: no message of theirs shown since the user's first
    one after it (a failed or held reply doesn't count)."""
    from companion.chats import shown
    first = optional(connection, "SELECT MIN(seq) AS seq FROM messages WHERE timeline_id=? AND role='user' AND seq>?",
                     (message['timeline_id'], after))
    if not first or first['seq'] is None:
        return True
    return optional(connection, f'SELECT id FROM messages WHERE timeline_id=? AND seq>? AND seq<? AND {shown()} '
                    'LIMIT 1', (message['timeline_id'], first['seq'], message['seq'], message['created_at'])) is None


def last_word(connection, message: dict) -> dict | None:
    """The companion's latest message shown before this one."""
    from companion.chats import shown
    return optional(connection, f'SELECT seq, text FROM messages WHERE timeline_id=? AND seq<? AND {shown()} '
                    'ORDER BY seq DESC LIMIT 1', (message['timeline_id'], message['seq'], message['created_at']))


def meant(sentence: str, found: re.Match) -> bool:
    before = SINCERE.sub(' ', sentence[:found.start()])
    return not NOT_MEANT.search(before) and not own_plans.PAST.search(before)


def raised(text: str, keys: list[str]) -> str | None:
    """The step among `keys` a user message brings up, else None."""
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', plain(text)):
        for key in keys:
            found = RAISES[key].search(sentence)
            if found and meant(sentence, found) and (key in SAID_IS_ENOUGH or ASKS.search(sentence)) and not \
                    re.search(r"\b(?:don'?t|do not|never|not)\b[^.!?]*$", sentence[:found.start()], re.IGNORECASE) \
                    and not (key in ABOUT_OTHERS and OTHERS.search(sentence[:found.start()])):
                return key
    return None


def confessed(text: str) -> bool:
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', plain(text)):
        found = FEELINGS.search(sentence)
        if found and meant(sentence, found) and not re.search(r"\b(?:don'?t|do not|never|not)\b[^.!?]*$",
                                                              sentence[:found.start()], re.IGNORECASE):
            return True
    return False


def note(connection, message: dict, companion: dict, timestamp: str) -> bool:
    """A user message that answers a step they brought up, or brings one up itself: settled before the reply is
    written, so the reply says it. True when it was one of those."""
    if not ACTIVE or message['role'] != 'user' or not companion.get('active_timeline_id'):
        return False
    now = parse(message['created_at'])
    timeline_id = companion['active_timeline_id']
    if optional(connection, 'SELECT id FROM step_asks WHERE message_id=? OR answer_id=?', (message['id'], message['id'])):
        return True
    found = state(connection, companion, now)
    if found is None and not apart(connection, companion):  # "Something else" may become a couple.
        return other_turns(connection, companion, message, message['text'],
                           (last_word(connection, message) or {}).get('text') or '', now)
    if found is None or apart(connection, companion):
        return False  # On a break or broken up, asking to try again is read by companion/life/breakups.py.
    open_ask = next(iter(asks(connection, timeline_id, ('open',))), None)
    if open_ask and (said := answer_to(connection, open_ask, message)):
        settle_answer(connection, companion, open_ask, said, message, now, message['text'])
        return True
    if found['ladder'] == 'friendship':
        if confessed(message['text']) and may_fall(connection, companion, now):
            return friend_answers(connection, companion, found, message, now, message['text'])
    keys = upcoming(found)
    key = raised(message['text'], keys) if keys else None
    if key is None:
        return raised_family(connection, companion, found, message, now)
    return answers(connection, companion, found, key, message, now, message['text'])


def said_in_person(connection, companion: dict, line: dict, their_last: str = '') -> bool:
    """A line the user says to them face to face in the Story (companion/story_visits.py), read as `note` reads a
    text: an answer to a step they brought up, feelings told to a friend, or a step the user brings up (starting a
    family stays with chat). There is no chat turn to go by, so an answer counts only when it names the step, or is a
    plain yes or no right after their own line in the scene named it. True when it was one of those."""
    if not ACTIVE or not companion.get('active_timeline_id'):
        return False
    if optional(connection, 'SELECT id FROM step_asks WHERE message_id=? OR answer_id=?', (line['id'], line['id'])):
        return True
    now, text = parse(line['created_at']), out_loud(line['text'])
    found = state(connection, companion, now)
    if found is None and not apart(connection, companion):  # "Something else" may become a couple.
        return other_turns(connection, companion, line, text, out_loud(their_last), now)
    if found is None or apart(connection, companion):
        return False
    open_ask = next(iter(asks(connection, companion['active_timeline_id'], ('open',))), None)
    # Starting a family or separating is settled in chat, where the whole turn is read.
    if open_ask and open_ask['ladder'] != FAMILY_LADDER and \
            (said := answer_in_person(open_ask, text, out_loud(their_last))):
        settle_answer(connection, companion, open_ask, said, line, now, text)
        return True
    if found['ladder'] == 'friendship' and confessed(text) and may_fall(connection, companion, now):
        return friend_answers(connection, companion, found, line, now, text)
    keys = upcoming(found)
    key = raised(text, keys) if keys else None
    return answers(connection, companion, found, key, line, now, text) if key else False


SPOKEN = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')


def out_loud(text: str) -> str:
    """What a line of the story says out loud: the words in quotation marks when it has any (the rest is what they
    do), else all of it. In a text, quoted words are someone else's and are left out (`plain`); in a scene they are
    the speech."""
    said = [first or second for first, second in SPOKEN.findall(text)]
    return ' '.join(said) if said else text


def answer_in_person(row: dict, text: str, their_last: str) -> str | None:
    """'yes', 'not_yet' or 'no' when a line said in person answers the step that is waiting, else None."""
    reader = reader_of(row['step'])
    if said_itself(row['step'], text):
        return 'yes'
    if names_step(row['step'], text):
        return reader(text)
    return clear(text, reader) if names_step(row['step'], their_last) else None


def raised_family(connection, companion: dict, found: dict, message: dict, now) -> bool:
    """The user brings up starting a family once they live together, or another child once one has been home a
    while (companion/life/parenthood.py answers)."""
    from companion.life import parenthood
    for step in (FAMILY, SIBLING):
        # Another child no sooner than a year and a half after the last came home, raised by either of them.
        if parenthood.still_due(connection, companion, found, step.key, local_today(companion, now)) and \
                raised(message['text'], [step.key]):
            return parenthood.raised_by_user(connection, companion, found, message, now, step)
    return False


def upcoming(found: dict) -> list[str]:
    """The steps the user can bring up: in a romance, what is left of any order and the next in order (the next two with
    a key to their place: an engagement can come before moving in); in a friendship, the next two."""
    ladder = LADDERS[found['ladder']]
    ahead = [step for step in ladder[index_of(found['ladder'], found['step']) + 1:]
             if not in_any_order(found['ladder'], step.key)]
    have = {item['step'] for item in found['steps']}
    rest = left(found['ladder'], have)
    found_steps = [*rest, *ahead[:2 if 'key' in have or not rest else 1]]
    return [step.key for step in ladder if step in found_steps and step.asks]


def settle_answer(connection, companion: dict, row: dict, said: str, message: dict, now, text: str) -> None:
    timestamp = stamp(now)
    connection.execute('UPDATE step_asks SET status=?, answer_id=?, settled_at=? WHERE id=?',
                       (said, message['id'], timestamp, row['id']))
    day = local_today(companion, now)
    if row['ladder'] == FAMILY_LADDER:
        from companion.life import parenthood
        parenthood.answered(connection, companion, row, said, message, now)
        if row['step'] == STAY.key:
            return  # Never a step reached: the answer settles it.
    if said != 'yes':
        if row['step'] == CONFESSION:
            awkward(connection, companion, row, now)
        elif row['step'] == 'engaged':
            from companion.life import wedding
            wedding.answered(connection, companion, row, said, now)
        return
    if row['step'] == CONFESSION:
        become_romance(connection, companion, row['id'], day, timestamp, as_couple(text))
        return
    insert_step(connection, companion['active_timeline_id'], row['ladder'], row['step'], day, 'them', timestamp,
                row['id'])
    if row['step'] == COUPLE_STEP:
        became_couple(connection, companion, text, now)
    if row['step'] == 'engaged':
        from companion.life import wedding
        wedding.answered(connection, companion, row, said, now)


def became_couple(connection, companion: dict, text: str, now) -> None:
    """The day they became a couple is remembered (companion/life/firsts.py), once, and so is the user saying they stay
    free to see others."""
    from companion.life import firsts
    firsts.couple(connection, companion, stamp(now))
    if not_only(text):
        choose_only_us(connection, companion, False, now)


def answers(connection, companion: dict, found: dict, key: str, message: dict, now, text: str) -> bool:
    """The user brought a step up: the engine decides the companion's answer, and yes takes them there, with being a
    couple when the same message asks for that too ("I love you. Can we make this official?")."""
    timeline_id, timestamp = companion['active_timeline_id'], stamp(now)
    step = step_of(found['ladder'], key)
    for row in asks(connection, timeline_id, ('planned',)):
        connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (timestamp, row['id']))
    found_facts = facts(connection, companion, found, step, now)
    have = {item['step'] for item in found['steps']}
    skipped = [item for item in brings(found['ladder'], key) if item != key and item not in have]
    found_facts['skips'] = len(skipped)
    if in_any_order(found['ladder'], key) and COUPLE_STEP not in have and raised(text, [COUPLE_STEP]):
        skipped.append(COUPLE_STEP)
    outcome = decide(connection, companion, 'steps:answer', f"steps:{timeline_id}:{USER}:{key}:you:{message['id']}",
                     found_facts, step.topic, now)
    status = 'yes' if outcome['picked'] == 0 else 'not_yet'
    row = insert_ask(connection, timeline_id, found['ladder'], key, 'you', status, timestamp, message_id=message['id'],
                     consequence_id=outcome['id'])
    if status == 'yes':
        day = local_today(companion, now)
        for item in [*skipped, key]:
            insert_step(connection, timeline_id, found['ladder'], item, day, 'you', timestamp, row['id'])
        if COUPLE_STEP in (*skipped, key):
            became_couple(connection, companion, text, now)
        for waiting_ask in asks(connection, timeline_id, ('open',)):  # Something they asked that this went past.
            if waiting_ask['step'] in (*skipped, key):
                connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?",
                                   (timestamp, waiting_ask['id']))
        if key == 'engaged':
            from companion.life import wedding
            wedding.answered(connection, companion, row, status, now)
    return True


# "Something else" becoming a couple -------------------------------------------------------------------------------------
# A relationship that is neither a friendship nor a romance has no ladder, so nothing read "so, are we a couple now?"
# and the user had to change the relationship by hand (tester, 2026-12-08). It turns the way a friendship does.

# Asking to be a couple, or saying they are one, in the user's words or the companion's own.
COUPLE = re.compile(r"\b(?:be my (?:boyfriend|girlfriend|partner|significant other|sweetheart|man|woman)|be (?:yours|"
                    r"mine|together|a couple|with you|with me)|(?:are|r) we (?:a couple|together|dating|official|a "
                    r"thing)|(?:we(?:'re| are)|makes us|call (?:us|this)) (?:a couple|together|dating|official)|make "
                    r"(?:it|this|us) official|go out with me|i'?m yours|you(?:'re| are) mine)\b", re.IGNORECASE)


def wants_them(text: str) -> bool:
    """Whether a message tells the other how they feel or asks to be a couple, said now and meant."""
    if confessed(text):
        return True
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', plain(text)):
        found = COUPLE.search(sentence)
        if found and meant(sentence, found) and not re.search(r"\b(?:don'?t|do not|never|not|can'?t)\b[^.!?]*$",
                                                              sentence[:found.start()], re.IGNORECASE):
            return True
    return False


def other_turns(connection, companion: dict, message: dict, text: str, their_last: str, now) -> bool:
    """"Something else" and the user says how they feel or asks to be a couple: the engine decides whether they feel
    the same, as for a friend, unless the two have already kissed. Or the companion said it first, in their own
    words, and the user's line is a plain yes: what was said stands. Either way a yes makes them a couple from today."""
    if companion['version']['definition'].get('relationship') != 'other' or not may_fall(connection, companion, now):
        return False
    from companion.life import firsts
    timeline_id, timestamp = companion['active_timeline_id'], stamp(now)
    if wants_them(text):
        if not firsts.known(connection, companion, firsts.KISS_SUBJECT):
            return friend_answers(connection, companion, {}, message, now, text)
        # They have kissed: how they feel was shown already, so there is nothing left for the engine to weigh.
        row = insert_ask(connection, timeline_id, 'friendship', CONFESSION, 'you', 'yes', timestamp, message_id=message['id'])
    elif their_last and wants_them(their_last) and clear(text) == 'yes':
        row = insert_ask(connection, timeline_id, 'friendship', CONFESSION, 'them', 'yes', timestamp)
        connection.execute('UPDATE step_asks SET answer_id=? WHERE id=?', (message['id'], row['id']))
    else:
        return False
    become_romance(connection, companion, row['id'], local_today(companion, now), timestamp,
                   as_couple(text) or as_couple(their_last))
    return True


def friend_answers(connection, companion: dict, found: dict, message: dict, now, text: str) -> bool:
    """The user told a friend how they feel: the engine decides whether the friend feels the same."""
    from companion.memory import closeness
    timeline_id, timestamp = companion['active_timeline_id'], stamp(now)
    level = closeness.state(connection, companion, now)['level']
    outcome = decide(connection, companion, 'steps:friend_answer', f"steps:{timeline_id}:{USER}:feelings:{message['id']}",
                     {'drama': drama(connection), 'closeness': level}, 'how you feel', now)
    status = 'yes' if outcome['picked'] == 0 else 'no'
    row = insert_ask(connection, timeline_id, 'friendship', CONFESSION, 'you', status, timestamp,
                     message_id=message['id'], consequence_id=outcome['id'])
    if status == 'yes':
        become_romance(connection, companion, row['id'], local_today(companion, now), timestamp,
                       as_couple(text))
    return True


def as_couple(text: str) -> bool:
    """Whether the words ask to be a couple, not only to go out: "be my partner", "are we official?"."""
    return bool(COUPLE.search(re.sub(r'go out with me|we dating', ' ', plain(text or ''), flags=re.IGNORECASE)))


def become_romance(connection, companion: dict, ask_id: str, day: date, timestamp: str,
                   couple: bool = False) -> None:
    """A friendship that turned, or "Something else" that became a couple: a new character version with the
    relationship set to romance (the saved one, without life chapters on top), dating from today, a couple when that is
    what was asked (`couple`), and a shared memory of it (companion/life/firsts.py)."""
    from companion.characters import insert_version
    from companion.database import decode, one
    from companion.life import firsts
    from companion.models import CharacterDefinition
    row = one(connection, 'SELECT definition, number FROM character_versions WHERE id=?', (companion['active_version_id'],))
    was = decode(row['definition'])
    saved = CharacterDefinition.model_validate({**was, 'relationship': 'romance'})
    version_id = insert_version(connection, companion['id'], row['number'] + 1, saved,
                                BECAME.get(was.get('relationship'), BECAME['friendship']), timestamp)
    connection.execute('UPDATE companions SET active_version_id=? WHERE id=?', (version_id, companion['id']))
    for key in ('dating', COUPLE_STEP) if couple else ('dating',):
        insert_step(connection, companion['active_timeline_id'], 'romance', key, day, 'confession', timestamp, ask_id)
    (firsts.couple if couple else firsts.dating)(connection, companion, timestamp)


# The version history's note for the turn.
BECAME = {'friendship': 'Friends who fell for each other', 'other': 'Became a couple'}


def awkward(connection, companion: dict, row: dict, now) -> None:
    """They told the user how they feel and the user would rather stay friends: things are awkward for a few days."""
    from companion.memory import pairs
    if row['side'] != 'them':
        return
    day = local_today(companion, now)
    consequences.add_mark(connection, {
        'timeline_id': companion['active_timeline_id'], 'consequence_id': row['consequence_id'] or row['id'],
        'holder': pairs.companion_key(companion['id']), 'kind': 'mood', 'amount': -1, 'about': None,
        'note': f"{companion['version']['definition']['name'].split()[0]} feels awkward after saying how they feel",
        'told': "Things have felt a little awkward since you told the user how you feel and they said they'd rather "
                "stay friends. You're getting past it and you still want the friendship.",
        'starts_on': day.isoformat(), 'ends_on': (day + timedelta(days=AWKWARD_DAYS)).isoformat()}, stamp(now))


# What the chat context says -----------------------------------------------------------------------------------------------

ANSWERED = {
    'yes': 'The user just said yes to {topic}. It is new and it matters to you: react in your own words.',
    'not_yet': "The user just said they aren't ready for {topic} yet. Take it gracefully, with no pressure; you can "
               'come back to it another time.',
    'no': 'The user just said no to {topic}. It stings a little, but you respect it, and things stay as they are.',
    'lapsed': '',
}
YOUR_ANSWER = {
    'yes': 'The user just brought up {topic}. Your answer is yes: say so in your own words and mean it.',
    'not_yet': "The user just brought up {topic}. You aren't ready for that yet ({why}): say so kindly in your own "
               'words, without closing the door.',
    'no': 'The user just brought up {topic}. Your answer is no ({why}): say so kindly and honestly in your own words.',
}
CONFESSED = {
    'yes': 'You told the user you have feelings for them, and they just said they feel the same. You are dating now: '
           'it is new, and you are happy.',
    'no': "You told the user you have feelings for them, and they just said they'd rather stay friends. It stings, but "
          'you take it gracefully and keep the friendship.',
}
TOLD = {
    'yes': 'The user just told you they have feelings for you, and you feel the same: say so in your own words. You '
           'are dating now.',
    'no': "The user just told you they have feelings for you. You don't feel that way about them: say so kindly and "
          'honestly in your own words, and that you want to keep the friendship.',
}
# "Something else" is not a friendship to keep: a bodyguard, a rival, a housemate.
TOLD_OTHER = ("The user just told you they have feelings for you. You don't feel that way about them: say so kindly "
              "and honestly in your own words, and that you'd like the two of you to stay as you are.")
STAYED = ('The user just said they want to stay together as you are, without children. You accept it: say so in your '
          'own words, warmly. This settles it; do not bring up children again.')
WAITING = ('Earlier you brought up {topic} with the user and they have not answered yet. If they answer now, take it '
           'as they mean it; do not ask again.')


def fresh_lines(connection, companion: dict, now, turn: set[str]) -> list[tuple[str, str]]:
    """Lines for the turn being answered: an answer just given, or a step the user just brought up."""
    if not turn:
        return []
    marks = ','.join('?' * len(turn))
    rows = many(connection, f'SELECT * FROM step_asks WHERE timeline_id=? AND (answer_id IN ({marks}) OR (side=? AND '
                f'message_id IN ({marks})))', (companion['active_timeline_id'], *turn, 'you', *turn))
    result = []
    for row in rows:
        topic = topic_of(row)
        if row['step'] == CONFESSION:
            text = (CONFESSED if row['side'] == 'them' else TOLD).get(row['status'], '')
            if text == TOLD['no'] and companion['version']['definition'].get('relationship') == 'other':
                text = TOLD_OTHER
        elif row['step'] == STAY.key:  # Separating is said in the 'breakup' section (companion/life/breakups.py).
            text = STAYED if row['status'] == 'yes' else ''
        elif row['side'] == 'them':
            text = ANSWERED.get(row['status'], '').format(topic=topic)
        else:
            text = YOUR_ANSWER.get(row['status'], '').format(topic=topic, why=reason(connection, row))
        if text:
            result.append((f"step-ask:{row['id']}:{row['status']}", f'- {text}'))
    return result


def topic_of(row: dict) -> str:
    step = step_of(row['ladder'], row['step'])
    return step.topic if step else 'how you feel'


def reason(connection, row: dict) -> str:
    """Why they aren't ready, from the strongest reason the engine had against yes. A no is only ever to starting a
    family (companion/life/parenthood.py): they don't want children."""
    from companion.database import decode
    if row['status'] == 'no':  # Another child: one is enough for them.
        return 'one child feels like enough for you' if row.get('step') == SIBLING.key else REASON_WORDS["doesn't want children"]
    found = optional(connection, 'SELECT options FROM consequences WHERE id=?', (row['consequence_id'] or '',))
    reasons = decode(found['options'])[0]['reasons'] if found else []
    against = [text for text in reasons if any(word in text for word in ('sooner', 'close enough', 'slow', 'low lately',
                                                                         'skips', 'children', 'youngest'))]
    return 'it feels too soon' if not against else REASON_WORDS.get(next(
        (key for key in REASON_WORDS if key in against[0]), ''), 'it feels too soon')


REASON_WORDS = {'sooner': 'it feels too soon', 'close enough': "you don't feel close enough yet",
                'slow': 'you like to take things slowly', 'low lately': "you've been low lately",
                'skips': "it's a big jump from where you are", "doesn't want children": "you don't want children",
                'someday thing': 'you see children as a someday thing',
                'youngest': 'your youngest is still little'}


def context_lines(connection, companion: dict, now, turn: set[str], group: bool = False) -> list[tuple[str, str]]:
    """(identity, line) for the 'steps' section: where things stand, something they brought up that waits for an
    answer, and an answer just given."""
    found = state(connection, companion, now, write=False)
    if found is None or apart(connection, companion) == 'ended':
        # Exes: the 'breakup' section says where they stand (companion/life/breakups.py); a child on the way goes on.
        from companion.life import parenthood
        # "Something else" who was just told how the user feels has no ladder, and still an answer to give.
        return parenthood.journey_lines(connection, companion, now) + (
            fresh_lines(connection, companion, now, turn) if found is None else [])
    others = others_known(connection, companion, found, now)
    home = group_home(connection, companion) if group and found['step'] == 'moving_in' else ''
    result = [(f"steps:{found['ladder']}:{found['step']}:{others[0]}{':group' if home else ''}",
               context_line(found, others, home))]
    from companion.life import parenthood  # Imported here: parenthood reads this module.
    result += parenthood.context_lines(connection, companion, found, now)
    for row in asks(connection, companion['active_timeline_id'], ('open',)):
        if row['message_id'] and row['answer_id'] is None:
            result.append((f"step-ask:{row['id']}:open", '- ' + WAITING.format(
                topic='how you feel about them' if row['step'] == CONFESSION else topic_of(row))))
    return result + fresh_lines(connection, companion, now, turn)


def offer(packet, connection, companion: dict, now, recent: list[dict], group=None) -> None:
    """Adds the 'steps' section. In a group chat only where things stand."""
    turn = set()
    if group is None:
        for message in reversed(recent):
            if message['role'] != 'user':
                break
            turn.add(message['id'])
    for identity, text in context_lines(connection, companion, now, turn, group is not None):
        packet.offer('steps', identity, text)


def group_home(connection, companion: dict) -> str:
    """Whether they live together yet, and the plan when not, for the moving-in line in a group chat."""
    from companion.life import moving_in  # Imported here: moving_in reads the steps ladder.
    if moving_in.living(connection, companion):
        return 'You live together.'
    row = moving_in.current(connection, companion['active_timeline_id'])
    if row is None:
        return "You have decided to live together, but you don't live together right now."
    plan = moving_in.joiner_line(connection, row) if moving_in.joins(row) else moving_in.plan_line(connection, row)
    return f"You have decided to live together and haven't moved in yet: {plan[:1].lower()}{plan[1:]}"


# Anniversaries and the scrapbook ---------------------------------------------------------------------------------------------

def anniversaries(connection, companion: dict, day: date, ahead: int) -> list[dict]:
    """Steps whose anniversary falls within `ahead` days: {step, did, on (the day reached), date, years}. A step the
    app started them at from how they know each other has no real date, so no anniversary."""
    from companion.life import occasions
    found = state(connection, companion, now_for(day, companion), write=False)
    if found is None or apart(connection, companion) == 'ended':
        return []
    result = []
    for item in found['steps']:
        if item['how'] in ('history', 'start'):
            continue
        reached_on = date.fromisoformat(item['on'])
        for offset in range(ahead + 1):
            when = day + timedelta(days=offset)
            years = when.year - reached_on.year
            if years >= 1 and occasions.on(when, reached_on.strftime('%m-%d')):
                result.append({'step': item['step'], 'did': step_of(found['ladder'], item['step']).did,
                               'on': item['on'], 'date': when, 'days': offset, 'years': years})
    return result


def now_for(day: date, companion: dict):
    from datetime import datetime, time
    return datetime.combine(day, time(12), zone(companion['version']['timezone']))


def scrapbook_items(connection, companion: dict, low: str, high: str) -> list[dict]:
    """The steps reached in a stretch of time, for the scrapbook's "How you got closer" page."""
    result = []
    for ladder in (*LADDERS, *SIDE):
        for row in reached(connection, companion['active_timeline_id'], ladder):
            if row['how'] in ('history', 'start') or not low <= row['reached_on'] <= high:
                continue
            step = step_of(ladder, row['step'])
            result.append({'date': row['reached_on'], 'text': f'You {step.did}'})
    return result


# The Character page -----------------------------------------------------------------------------------------------------------

def view(connection, companion: dict, now, show_odds: bool) -> dict:
    """Where the user and this companion stand, the ladder, what was brought up lately, and the lock."""
    found = state(connection, companion, now, write=False)
    lock = just_friends(connection, companion['id'])
    if found is None:
        return {'ladder': None, 'just_friends': lock}
    planned = None
    if show_odds:
        row = next(iter(asks(connection, companion['active_timeline_id'], ('planned',))), None)
        planned = {'step': row['step'], 'due_on': row['due_on'], 'consequence_id': row['consequence_id'],
                   'topic': topic_of(row)} if row else None
    recent = many(connection, "SELECT * FROM step_asks WHERE timeline_id=? AND status NOT IN ('planned', 'dropped') "
                  'ORDER BY created_at DESC LIMIT 6', (companion['active_timeline_id'],))
    from companion.life import moving_in
    moving = moving_in.view(connection, companion, now, show_odds)
    if moving and moving['joins'] and moving['status'] != 'moved' and found['step'] == 'moving_in':
        # Not living together until moving day: the panel stands at the step before (picking Living together moves
        # them in now, companion/life/moving_in.py `move_in_now`).
        before = step_of('romance', COUPLE_STEP)
        found = {**found, 'text': not_moved_text(found['text'], moving['status']), 'step': before.key,
                 'label': before.label, 'next': 'moving_in', 'next_label': step_of('romance', 'moving_in').label}
    elif moving is None and found['step'] == 'moving_in' and moving_in.moved_apart(connection, companion):
        # Living apart again (the user moved city, say).
        found = apart_view(found, moving_in.latest(connection, companion['active_timeline_id']))
    listed = with_family(connection, companion, found)
    if len(listed) > len(found['steps']):  # Beside the ladder: the summary says it, the step picker stays on the ladder.
        found = {**found, 'text': f"{found['text']}, {FAMILY.state}"}
    if found['ladder'] == 'romance' and found['step'] != 'dating' and not found['only_us']:
        found = {**found, 'text': f"{found['text']}, also seeing others"}  # Said only when it is not the usual case.
    return {**found, 'steps': listed, 'just_friends': lock, 'today': local_today(companion, now).isoformat(),
            'can_fall': found['ladder'] == 'friendship', 'planned': planned, 'moving_in': moving,
            'asks': [{'id': row['id'], 'step': row['step'], 'side': row['side'], 'status': row['status'],
                      'topic': 'how you feel' if row['step'] == CONFESSION else topic_of(row),
                      'on': parse(row['created_at']).astimezone(zone(companion['version']['timezone'])).date().isoformat(),
                      'consequence_id': row['consequence_id'] if show_odds else None} for row in recent]}


def with_family(connection, companion: dict, found: dict) -> list[dict]:
    """The steps so far in the order they happened, with starting a family (and another child) among them
    (companion/life/parenthood.py)."""
    if found['ladder'] != 'romance':
        return found['steps']
    rows = reached(connection, companion['active_timeline_id'], FAMILY_LADDER)
    items = [{'step': row['step'], 'label': step_of(FAMILY_LADDER, row['step']).label, 'on': row['reached_on'],
              'how': row['how']} for row in rows]
    return sorted([*found['steps'], *items], key=lambda entry: entry['on'])


def not_moved_text(text: str, status: str) -> str:
    """Moving into a home the user shares with another partner: not living together until moving day."""
    words = 'moving in soon' if status == 'moving' else 'waiting to move in'
    if text.endswith(', living together'):
        return text.removesuffix('living together') + words
    return words.capitalize()


def apart_view(found: dict, row: dict | None) -> dict:
    """The panel while living apart again: the line and the picker's Living together both read "Living apart for
    now", with no step to set; `apart` says since when and who moved ('you' the user, 'them' the companion), for the
    line under the steps."""
    label = 'Living apart for now'
    return {**found, 'text': apart_text(found['text']), 'label': label,
            'apart': {'since': row['out_on'], 'by': row['out_who']} if row and row['out_on'] else None,
            'ladder_steps': [{**item, 'label': label} if item['step'] == 'moving_in' else item
                             for item in found['ladder_steps']]}


def apart_text(text: str) -> str:
    """Living together decided, but living apart again: "Together 2 years, living apart for now"."""
    if text.endswith(', living together'):
        return text.removesuffix('living together') + 'living apart for now'
    return 'Living apart for now'


def set_step(connection, companion: dict, key: str, now) -> None:
    """The user sets where things stand: a step further along is reached today (and any in order between), one further
    back takes the ones in order after it back. "I love you", their people and a key are set on their own and stay
    where they are; an engagement or a wedding set by hand takes them as done, and the user can take one back. Open and
    planned asks give way."""
    ladder = ensure(connection, companion, now)
    require(ladder is not None, 'Only a romance or a friendship has steps.', 422)
    require(step_of(ladder, key) is not None, 'Pick one of the steps.', 422)
    timeline_id, timestamp = companion['active_timeline_id'], stamp(now)
    rows = reached(connection, timeline_id, ladder)
    have = {row['step'] for row in rows}
    wanted = brings(ladder, key)
    if not in_any_order(ladder, key):
        for row in rows:
            if row['step'] not in wanted and not in_any_order(ladder, row['step']):
                connection.execute('UPDATE relationship_steps SET undone_at=? WHERE id=?', (timestamp, row['id']))
        if key in ('engaged', 'married') and key not in have:
            wanted = [step.key for step in LADDERS[ladder][:index_of(ladder, key) + 1]]
    day = local_today(companion, now)
    for item in wanted:
        if item not in have:
            insert_step(connection, timeline_id, ladder, item, day, 'set', timestamp)
    drop_asks(connection, timeline_id, timestamp)
    from companion.life import parenthood  # Imported here: parenthood reads this module.
    parenthood.follow_step(connection, companion, now)


def drop_asks(connection, timeline_id: str, timestamp: str) -> None:
    for row in asks(connection, timeline_id, ('planned', 'open')):
        connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (timestamp, row['id']))


def take_back(connection, companion: dict, key: str, now) -> None:
    """The user says one of the steps of any order has not happened: it goes, and the others stay."""
    ladder = ensure(connection, companion, now)
    require(ladder is not None and in_any_order(ladder, key), 'That step can not be taken back on its own.', 422)
    timeline_id, timestamp = companion['active_timeline_id'], stamp(now)
    connection.execute('UPDATE relationship_steps SET undone_at=? WHERE timeline_id=? AND other=? AND ladder=? AND step=? '
                       'AND undone_at IS NULL', (timestamp, timeline_id, USER, ladder, key))
    drop_asks(connection, timeline_id, timestamp)


def put_back(connection, companion: dict, key: str, now) -> None:
    """Undo for a step taken back: it stands again as it was, on its own day."""
    ladder = ensure(connection, companion, now)
    require(ladder is not None and in_any_order(ladder, key), 'That step can not be put back.', 422)
    timeline_id = companion['active_timeline_id']
    if any(row['step'] == key for row in reached(connection, timeline_id, ladder)):
        return
    row = optional(connection, 'SELECT id FROM relationship_steps WHERE timeline_id=? AND other=? AND ladder=? AND step=? '
                   'ORDER BY undone_at DESC LIMIT 1', (timeline_id, USER, ladder, key))
    require(row is not None, 'That step can not be put back.', 422)
    connection.execute('UPDATE relationship_steps SET undone_at=NULL WHERE id=?', (row['id'],))


def choose_only_us(connection, companion: dict, only: bool, now) -> None:
    """The user says whether the two of them only see each other. Back at what the app would say, it is the app's
    again, so two people dating who become a couple later are still taken to be exclusive."""
    found = state(connection, companion, now)
    require(found is not None and found['ladder'] == 'romance', 'Only a romance has this.', 422)
    save_setting(connection, companion['id'], 'only_us', None, stamp(now))
    if only != only_us(connection, companion, found['step']):
        save_setting(connection, companion['id'], 'only_us', int(only), stamp(now))


def set_date(connection, companion: dict, key: str, day: date, now) -> None:
    """The user says when a step happened (the app only knows the day it heard of it: a couple since last night was
    "since today"). The steps that go in order stay in order: one before it that was later, or one after it that was
    earlier, moves to the same day. A step with no date of its own (where the app started them, from how they know each
    other) has one from now on: the user's."""
    ladder = ensure(connection, companion, now)
    require(ladder is not None, 'Only a romance or a friendship has steps.', 422)
    rows = reached(connection, companion['active_timeline_id'], ladder)
    require(any(row['step'] == key for row in rows), 'You are not at that step yet.', 422)
    require(day <= local_today(companion, now), 'Pick today or a day before it.', 422)
    at, chosen, alone = index_of(ladder, key), day.isoformat(), in_any_order(ladder, key)
    for row in rows:
        index = index_of(ladder, row['step'])
        if index != at and (alone or in_any_order(ladder, row['step'])):
            continue
        if index == at or (index < at and row['reached_on'] > chosen) or (index > at and row['reached_on'] < chosen):
            connection.execute("UPDATE relationship_steps SET reached_on=?, how=CASE WHEN how IN ('start', 'history') "
                               "THEN 'set' ELSE how END WHERE id=?", (chosen, row['id']))


def copy_open(connection, parent_id: str, new_id: str, cutoff: str, ids: dict) -> dict[str, str]:
    """A branch (companion/timelines.py) keeps what was brought up and not yet answered at its fork: still open there,
    so the answer on the branch counts. The copies' ids by original id."""
    copied = {}
    for row in many(connection, "SELECT * FROM step_asks WHERE timeline_id=? AND status NOT IN ('planned', 'dropped') "
                    'AND created_at<? AND (settled_at IS NULL OR settled_at>=?)', (parent_id, cutoff, cutoff)):
        copied[row['id']] = identifier()
        connection.execute('INSERT INTO step_asks (id, timeline_id, other, ladder, step, side, status, due_on, message_id, '
                           "consequence_id, round, created_at) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?, NULL, ?, ?)",
                           (copied[row['id']], new_id, row['other'], row['ladder'], row['step'], row['side'],
                            row['due_on'], ids.get(row['message_id']), row['round'], row['created_at']))
    return copied


def save_setting(connection, companion_id: str, column: str, value: int | None, timestamp: str) -> None:
    connection.execute(f'INSERT INTO step_settings (companion_id, {column}, updated_at) VALUES (?, ?, ?) '
                       f'ON CONFLICT(companion_id) DO UPDATE SET {column}=excluded.{column}, '
                       'updated_at=excluded.updated_at', (companion_id, value, timestamp))


def set_lock(connection, companion: dict, locked: bool, timestamp: str) -> None:
    save_setting(connection, companion['id'], 'just_friends', int(locked), timestamp)
    if locked:
        for row in asks(connection, companion['active_timeline_id'], ('planned',)):
            if row['step'] == CONFESSION:
                connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (timestamp, row['id']))


def reach_again(connection, row: dict, today: date, timestamp: str) -> None:
    """An answer made a yes: the step, any in order it skips, and whatever the same yes had reached before."""
    have = {item['step'] for item in reached(connection, row['timeline_id'], row['ladder'])}
    before = [item['step'] for item in many(connection, 'SELECT DISTINCT step FROM relationship_steps WHERE ask_id=?',
                                            (row['id'],))]
    for key in dict.fromkeys([*brings(row['ladder'], row['step']), *before]):
        if key not in have:
            insert_step(connection, row['timeline_id'], row['ladder'], key, today, 'you', timestamp, row['id'])


def change(connection, companion: dict, consequence_id: str, option: int, now) -> dict:
    """The user makes a decision go another way (Hidden values, "Why it went this way"): how soon they bring a step up
    moves its day; their answer to a step the user raised moves the step with it; a friend falling for the user plans
    the confession, or calls it off while it hasn't been said."""
    outcome = consequences.change(connection, consequence_id, option, stamp(now))
    require(outcome['timeline_id'] == companion['active_timeline_id'], 'That outcome is not on this timeline.', 404)
    row = optional(connection, 'SELECT * FROM step_asks WHERE consequence_id=?', (consequence_id,))
    timestamp, today = stamp(now), local_today(companion, now)
    if outcome['choice'] == 'steps:when' and row and row['status'] == 'planned':
        low, high = WHEN[option]
        offset = random.Random(f"{row['timeline_id']}:{row['step']}:{row['round']}:when").randint(low, high)
        connection.execute('UPDATE step_asks SET due_on=? WHERE id=?',
                           ((parse(row['created_at']).date() + timedelta(days=offset)).isoformat(), row['id']))
    elif outcome['choice'] == 'steps:answer' and row:
        status = 'yes' if option == 0 else 'not_yet'
        connection.execute('UPDATE step_asks SET status=? WHERE id=?', (status, row['id']))
        connection.execute('UPDATE relationship_steps SET undone_at=? WHERE ask_id=? AND undone_at IS NULL',
                           (timestamp, row['id']))
        if status == 'yes':
            reach_again(connection, row, today, timestamp)
    elif outcome['choice'] == 'steps:falls':
        if option == 1 and not row:
            for planned in asks(connection, companion['active_timeline_id'], ('planned',)):  # As `falls` does.
                connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?",
                                   (timestamp, planned['id']))
            insert_ask(connection, companion['active_timeline_id'], 'friendship', CONFESSION, 'them', 'planned',
                       timestamp, due_on=today + timedelta(days=1), consequence_id=consequence_id)
        elif option == 0 and row and row['status'] == 'planned':
            connection.execute("UPDATE step_asks SET status='dropped', settled_at=? WHERE id=?", (timestamp, row['id']))
    return consequences.by_id(connection, consequence_id)

