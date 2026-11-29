---
title: "I Built a Factory Control Plane for AI Agents in One Afternoon"
author: konrad
published: 2026-03-22T12:00:00Z
excerpt: "I've been running AI coding agents overnight for months with no visibility into what's happening. One afternoon, some wine, and a throwaway mockup later — I had a full ops dashboard with live terminal streaming."
tags: ["AI Workflows", "Claude Code", "Projects"]
---
<p>I&rsquo;ve been running AI coding agents overnight for months. Claude Code workers churn through tickets while I sleep — planning, coding, reviewing, deploying. A 7-phase pipeline handles the whole SDLC autonomously.</p>
<p>But I had no dashboard. Just CLI commands and push notifications. I knew what <em>shipped</em>. I didn&rsquo;t know what was <em>happening</em>.</p>
<p>Then I read Jess Martin&rsquo;s post about the Software Factory pattern, and something clicked.</p>
<h2 id="the-pattern">The Pattern</h2>
<p>Martin describes three layers of alternating determinism:</p>
<pre><code>Non-deterministic: Factory Operator (monitors, unblocks, fixes)
  └─ Deterministic: Workflow Pipeline (stations, phases, gates)
       └─ Non-deterministic: LLM Workers (implementation at each station)
</code></pre>
<p>The insight: <strong>the deterministic layer isn&rsquo;t scaffolding to discard as models improve. It&rsquo;s the control plane humans need to steer autonomous production.</strong></p>
<p>I&rsquo;d independently built almost exactly this architecture. My <code>dispatch</code> pipeline has seven phases (Planner → Worker → Reviewer → Verifier → Monitor → Reporter), adaptive error healing, and visual validation. The three-layer pattern was already there.</p>
<p>What was missing was the <em>surface</em> — the human interaction layer.</p>
<h2 id="one-afternoon-wine-and-cheese">One Afternoon, Wine, and Cheese</h2>
<p>So I built it. One session. Here&rsquo;s what happened.</p>
<p><strong>First</strong>, I had Claude Code generate a throwaway HTML mockup of the ideal control plane — an ops dashboard with assembly-line visualization, ticket flow, and operator controls. None of this code shipped. It was thinking-out-loud in HTML.</p>
<p><strong>Then</strong> I scaffolded the real thing:
- FastAPI backend that reads dispatch artifacts from the filesystem
- React + Vite + Tailwind frontend with pipeline view, ticket creation, and terminal embedding
- Security baked in from line 1: localhost-only, read-only default, subprocess array args, no telemetry</p>
<p><strong>The moment it all clicked</strong> was the terminal. Each dispatch worker runs in a named tmux session. I installed <a href="https://github.com/tsl0922/ttyd">ttyd</a> (one binary), wired up the API to spawn <code>ttyd -R</code> per worker, and embedded the terminal in an iframe. Click &ldquo;Attach Terminal&rdquo; and you get a live tmux session streaming in the browser via WebSocket.</p>
<p>I dispatched a real ticket from the browser, watched it appear in the pipeline view, clicked to attach the terminal, and saw the worker execute. The whole loop worked.</p>
<h2 id="what-i-learned">What I Learned</h2>
<p><strong>The throwaway mockup was essential.</strong> Not for code reuse — none of it shipped. But for thinking through what the control plane needed to <em>be</em>. The mockup had a factory floor visualization, operator panel, human controls. It shaped what the real UI focused on.</p>
<p><strong>Start with the data pipe.</strong> The first thing I tested was whether the backend could read real dispatch artifacts and return sensible state. 365 sessions parsed correctly on the first try. Everything else built on that foundation.</p>
<p><strong>Security from commit 1, not commit N.</strong> Localhost-only binding, controls disabled by default, terminal read-only. These aren&rsquo;t features to add later — they&rsquo;re constraints that shape every design decision.</p>
<p><strong>The terminal is the killer feature.</strong> Pipeline state and ticket creation are expected. But watching a live AI worker session stream in your browser? That&rsquo;s the moment it goes from &ldquo;monitoring tool&rdquo; to &ldquo;control plane.&rdquo;</p>
<h2 id="will-the-pipeline-get-bitter-lessoned">Will the Pipeline Get Bitter Lessoned?</h2>
<p>Martin asks whether models will eventually handle the entire SDLC as a single agent, making the deterministic pipeline unnecessary.</p>
<p>After six months of running this overnight, my answer: <strong>the pipeline stays, but for humans, not models.</strong> The LLM might not need the structure. But I need checkpoints to monitor, gates to intervene at, and a surface to steer from. That&rsquo;s not a limitation — it&rsquo;s the interface.</p>
<p>The factory floor isn&rsquo;t a constraint on the workers. It&rsquo;s the control plane for the operator.</p>
<h2 id="try-it">Try It</h2>
<p><a href="https://github.com/konradish/dispatch-factory">dispatch-factory</a> is open source (Apache 2.0). It works with any pipeline that runs workers in tmux sessions and writes JSON artifacts. You don&rsquo;t need my specific <code>dispatch</code> tool — just named tmux sessions and artifact files.</p>
<pre><code class="language-bash">git clone https://github.com/konradish/dispatch-factory.git
cd dispatch-factory
make install
cp .dispatch-factory.example.toml .dispatch-factory.toml
# Edit config to point at your artifacts directory
make dev
</code></pre>
<p>The factory is open. Come build on it.</p>
