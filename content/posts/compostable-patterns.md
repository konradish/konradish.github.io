---
title: "Stop Getting Attached to Your AI Tooling"
author: konrad
published: 2026-02-07T12:00:00Z
excerpt: "I spent five weeks building an orchestration system for AI agents. Two months later I deleted it. Here's what that taught me about building on ground that won't stop moving."
tags: ["AI Workflows", "Claude Code"]
---
<p>I spent five weeks building an orchestration system for AI agents. Two months later I deleted it. Here&rsquo;s what that taught me about building on ground that won&rsquo;t stop moving.</p>
<h2 id="six-windows">Six Windows</h2>
<p>I&rsquo;d been applying park documents manually. End of session, park the learnings. Open the project, ask Claude to apply them. Repeat for each project.</p>
<p>One morning I realized I could parallelize this. Six projects. Six VS Code windows. Six Claude Code sessions. Each working on applying parked learnings to their project&rsquo;s documentation.</p>
<p>Coffee in hand, scanning across windows. Answer a question here. Approve a change there. Context switches every thirty seconds. For about an hour, it felt like I&rsquo;d figured something out.</p>
<p>Then my working memory started to fail. Which project was waiting for input? Did I already answer that question or just think about answering it? By hour two I was approving things I should have questioned and missing notifications entirely.</p>
<p>The parallelization worked. My brain didn&rsquo;t scale.</p>
<h2 id="what-i-built">What I Built</h2>
<p>Six agents, one human, zero coordination. I needed to fix the coordination part.</p>
<p>I called it Hive. One orchestrator, many workers, structured communication through a file protocol:</p>
<pre><code>Orchestrator (you, in notes repo)
     |
     +-- Worker: project-a (background Claude session)
     +-- Worker: project-b (background Claude session)
     +-- Worker: project-c (background Claude session)
     +-- ... spawned on demand
</code></pre>
<p>Workers wrote questions to <code>status.json</code> and waited. The orchestrator polled for changes. You handled questions when you were ready, not when they interrupted.</p>
<table>
<thead>
<tr>
<th>Manual Parallel</th>
<th>Hive</th>
</tr>
</thead>
<tbody>
<tr>
<td>Interrupt-driven</td>
<td>Poll-driven</td>
</tr>
<tr>
<td>Questions demand immediate attention</td>
<td>Questions queue until you&rsquo;re ready</td>
</tr>
<tr>
<td>Context in your head</td>
<td>Context in status.json</td>
</tr>
<tr>
<td>Can&rsquo;t step away</td>
<td>Workers continue while you&rsquo;re gone</td>
</tr>
</tbody>
</table>
<p>It evolved over five weeks. Each week fixed the previous week&rsquo;s bottleneck:</p>
<ul>
<li><strong>Week 1</strong>: Manual multi-window chaos.</li>
<li><strong>Week 2</strong>: Built the status.json protocol.</li>
<li><strong>Week 3</strong>: Added transcript logging. Could review what happened while away.</li>
<li><strong>Week 4</strong>: Added session resume. Workers could pause and continue.</li>
<li><strong>Week 5</strong>: Used Hive to extract learnings from 50+ park documents across 9 projects.</li>
</ul>
<p>Bash scripts for spawning, monitoring, resuming. A polling loop. A work queue with priorities and dependencies. Rules I learned the hard way: the orchestrator never does the work, workers self-correct before asking, always run pre-flight checks.</p>
<p>Real infrastructure. It worked.</p>
<h2 id="then-the-platform-shipped-it">Then the Platform Shipped It</h2>
<p>Early 2026, Claude Code released Agent Teams. Built-in task lists. Built-in message passing. Built-in team coordination. Native context sharing instead of file protocols. Proper message delivery instead of polling.</p>
<p>I ran an audit with three agents comparing Hive to Agent Teams. Verdict: mostly obsolete. 233MB of worker directories. 2,550 lines of lesson index. 153 extracted lessons. All that value fit into 75 lines of memory file.</p>
<p>I started archiving.</p>
<h2 id="five-weeks-of-tuition">Five Weeks of Tuition</h2>
<p>Five weeks building. Two months using. One afternoon to archive. Sounds like wasted effort.</p>
<p>It wasn&rsquo;t. I didn&rsquo;t understand orchestration until I built it by hand. The principles I extracted (orchestrator never executes, context lives where it lives, workers need full project context) transferred directly to how I use Agent Teams now. I&rsquo;m faster with the built-in tool because I built the handmade version first.</p>
<p>What Hive taught me:</p>
<ul>
<li>When parallelization helps vs. when it&rsquo;s premature</li>
<li>File-based state is more durable than in-memory state</li>
<li>Polling beats interrupting for human attention management</li>
<li>The orchestrator&rsquo;s job is coordination, never execution</li>
<li>Workers with full project context outperform workers with instructions only</li>
</ul>
<p>Every one of those applies to Agent Teams. None of them are obvious from reading the docs.</p>
<h2 id="build-like-its-compost">Build Like It&rsquo;s Compost</h2>
<p>Any custom AI tooling you build today has a shelf life measured in months. Stop treating that as a problem. Treat it as a design constraint.</p>
<p><strong>Build for learning, not permanence.</strong> The value of Hive was the orchestration intuition I developed writing it, not the bash scripts.</p>
<p><strong>Extract principles before archiving.</strong> When I retired Hive, I pulled 153 lessons into a compact memory file. Implementation gone. Knowledge compounds.</p>
<p><strong>Notice when you&rsquo;re defending your tools.</strong> The moment I caught myself arguing &ldquo;but mine does X better&rdquo; against Agent Teams, I knew I was protecting the implementation instead of using the insight.</p>
<p><strong>Assume the platform will ship it in six months.</strong> This changes how you invest. Less polish, more learning. Ship the ugly version. Get the lesson. Move on.</p>
<h2 id="what-you-keep">What You Keep</h2>
<p>When the platform absorbs your pattern, the code is gone. The architecture diagrams are gone. The bash scripts are gone.</p>
<p>You keep the judgment. When to parallelize, when not to. How to isolate context. Why durable state matters. You learn those things by building something, using it under pressure, and watching where it breaks. Documentation doesn&rsquo;t teach that.</p>
<p>Five weeks building. Two months using. One afternoon to archive. 75 lines of extracted principles that make me better at every orchestration tool I touch from here on.</p>
<p>That&rsquo;s a good trade.</p>
<hr />
<p><em>Sources: <a href="https://www.anthropic.com/engineering/claude-code-best-practices">Claude Code best practices</a>, <a href="./rutter-pattern.html">The Rutter Pattern</a></em></p>
