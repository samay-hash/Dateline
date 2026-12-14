# Video part 1: the Ask page (about 3.5 minutes)

Read the **Say** lines slowly. If the screen shows something different, say what the screen shows.

## Before you press record

- Ask tab open, browser zoom 90%, the "Also answer without the graph" box ticked.
- Click the first example once so the model is warm, then reload the page.
- Loom: "Screen and camera", face bubble in the bottom-right corner.

## Who is who in the example (so you can explain it)

| Name | What it is |
|---|---|
| Sam Altman | CEO of OpenAI, the company behind ChatGPT. Fired on 17 November 2023, back five days later |
| TechCrunch | A technology news website |
| Fortune | A business magazine |
| HydraDB | The graph database everything is stored in |
| SelfGraph | The tool that reads each article and turns it into the graph |

## 1. Hello (10 s)

**Say:** "Hi, I'm Samay. This is Dateline, a research desk for the news, built on HydraDB and SelfGraph. Let me show you how it works."

## 2. The example, and why normal AI search fails (35 s). Point at the question box

**Say:** "Let me start with a famous story. In November 2023, OpenAI, the company behind ChatGPT, fired its CEO, Sam Altman. Many news outlets covered it. TechCrunch is a technology news site, and Fortune is a business magazine.
So here is a typical analyst question: did TechCrunch report on Sam Altman's firing before Fortune did?
This one question is about two different reports, from two publishers, on two dates. A normal AI search, called vector RAG, treats the whole question as one blob of text. It cannot tell which part is about TechCrunch and which part is about Fortune, and it does not know when anything was published."

*Matlab: ek sawaal me do reports hain; normal AI search ise ek hi cheez samajhta hai.*

## 3. What happens when you ask: the graph (35 s). Point at the diagram on the right

**Say:** "Dateline solves this with a graph. Here is one report from TechCrunch: 'Sam Altman ousted as OpenAI's CEO'. In the graph, this report is connected to its publisher, TechCrunch, to the day it came out, the 17th of November 2023, and to the people and companies it is about: Sam Altman, OpenAI and Microsoft. SelfGraph built these connections by reading every article, and HydraDB stores them. The archive has 609 reports from 49 publishers."

*Matlab: har report apne publisher, din, aur logon/companies se judi hai. Yahi graph hai.*

## 4. The five steps, with the same example (50 s). Point at each step

**Say:** "When I ask my question, five things happen.
One: it reads the question and finds two reports to look for, one from TechCrunch and one from Fortune.
Two: it walks the graph in HydraDB, from each publisher to its reports. That takes milliseconds, and leaves only a few candidates out of 609.
Three: the AI model looks at those few candidates and picks the report about Sam Altman's firing, one for TechCrunch and one for Fortune.
Four: it checks what the two reports share: here, Sam Altman, OpenAI and Microsoft.
Five: it writes the answer only from those two reports, with a source number on every sentence, and checks every source without using AI."

*Matlab: sawaal padha → graph me dono publishers ki reports → model ne sahi report chuni → common naam → source ke saath jawab.*

## 5. Why this is strong (25 s). Look at the camera

**Say:** "Why does this matter? The graph does the searching, so the AI does not have to guess. It is fast and cheap, about a tenth of a cent per question. And it is honest: every sentence has a checked source, and if the archive does not have the answer, it says so."

## 6. Live demo (60 s). Click the first example

**Say:** "Let's ask it."

When the answer appears:

- Point at the answer. **Say:** "The answer is yes. TechCrunch reported it on the 17th of November, and Fortune on the 18th." Click the number 1. "Each number opens the exact sentence it came from."
- Point at the green line. **Say:** "This green line means every citation was checked."
- Point at the "without the graph" line. **Say:** "And this is the same question without the graph. Keyword search could not answer, because it never found the Fortune report. That is the difference the graph makes."
- Point at the left column. **Say:** "On the left is what happened, step by step, with real timings from HydraDB."
- Point at the path diagram. **Say:** "And this is the path through the graph."

## 7. What else you can ask (20 s). Point at the example list

**Say:** "You can ask about any person, company or outlet in the archive, compare two reports, or ask what happened in a time window. It understands questions typed quickly in lower case, like this one. And if you ask about something that is not in the archive, like the iPhone 16, it tells you it is not there."

## 8. Move on (5 s)

**Say:** "Next, the tool for due-diligence analysts: Screen a name."
