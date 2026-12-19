<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { askQuestion, getSources } from './services/api'
import type { ChatResponse, SourceInfo } from './types/api'

const question = ref('')
const answer = ref<ChatResponse | null>(null)
const source = ref<SourceInfo | null>(null)
const error = ref('')
const loading = ref(false)
const copied = ref(false)

const examples = [
  'Quels sont les devoirs déontologiques des journalistes ?',
  'Que prévoit le Code pour le droit de réponse dans la presse écrite ?',
  'Quelles obligations s’appliquent aux entreprises de presse en ligne ?',
]

onMounted(async () => {
  try {
    source.value = await getSources()
  } catch {
    source.value = null
  }
})

async function submit(value = question.value) {
  const trimmed = value.trim()
  if (!trimmed || loading.value) return
  question.value = trimmed
  error.value = ''
  answer.value = null
  loading.value = true
  try {
    answer.value = await askQuestion(trimmed)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Une erreur inattendue est survenue.'
  } finally {
    loading.value = false
  }
}

function copyAnswer() {
  if (!answer.value) return
  void navigator.clipboard.writeText(answer.value.answer)
    .then(() => {
      copied.value = true
      window.setTimeout(() => { copied.value = false }, 1800)
    })
}

function reset() {
  question.value = ''
  answer.value = null
  error.value = ''
}
</script>

<template>
  <main class="page-shell">
    <header class="topbar">
      <a class="brand" href="#" aria-label="Accueil">
        <span class="brand-mark">SN</span>
        <span>Repères de presse</span>
      </a>
      <span class="edition">ÉDITION DOCUMENTAIRE · 2017</span>
    </header>

    <section class="hero">
      <div class="eyebrow"><span class="live-dot"></span> Corpus juridique sénégalais</div>
      <h1>Interroger le Code<br /><em>de la Presse du Sénégal</em></h1>
      <p class="intro">
        Des réponses documentées à partir du texte de la loi n° 2017-27.
        Chaque réponse indique les articles et pages qui la fondent.
      </p>
      <div class="source-note" v-if="source">
        <span class="source-icon">§</span>
        <span>{{ source.source_version }}<small>{{ source.articles_indexed }} articles indexés · Version {{ source.index_version }}</small></span>
      </div>
      <div class="source-note" v-else>
        <span class="source-icon">§</span>
        <span>Code de la Presse du Sénégal<small>Connexion à l’index en attente</small></span>
      </div>
    </section>

    <section class="workspace" aria-label="Assistant documentaire">
      <form class="question-card" @submit.prevent="submit()">
        <label for="question">Votre question</label>
        <textarea
          id="question"
          v-model="question"
          maxlength="2000"
          placeholder="Ex. Quel est le délai pour exercer un droit de réponse ?"
          rows="3"
          :disabled="loading"
          @keydown.ctrl.enter="submit()"
          @keydown.meta.enter="submit()"
        ></textarea>
        <div class="form-footer">
          <span class="input-hint">Réponses fondées uniquement sur le corpus fourni</span>
          <button class="submit-button" type="submit" :disabled="loading || !question.trim()">
            {{ loading ? 'Analyse en cours…' : 'Poser la question' }}
            <span aria-hidden="true">↗</span>
          </button>
        </div>
      </form>

      <div class="examples">
        <span class="examples-label">POUR EXPLORER</span>
        <button v-for="example in examples" :key="example" type="button" @click="submit(example)">
          {{ example }} <span aria-hidden="true">↗</span>
        </button>
      </div>

      <div v-if="loading" class="loading-panel" role="status">
        <span class="spinner"></span>
        <span>Vérification des sources et préparation de la réponse…</span>
      </div>

      <div v-if="error" class="error-panel" role="alert">
        <strong>La réponse n’a pas pu être chargée.</strong>
        <span>{{ error }}</span>
      </div>

      <article v-if="answer" class="answer-card">
        <div class="answer-header">
          <span class="status-pill" :class="`status-${answer.status}`">
            {{ answer.status === 'answered' ? 'RÉPONSE SOURCÉE' : answer.status === 'refused' ? 'DEMANDE REFUSÉE' : 'CORPUS INSUFFISANT' }}
          </span>
          <button v-if="answer.status === 'answered'" class="copy-button" type="button" @click="copyAnswer">
            {{ copied ? 'Copié ✓' : 'Copier la réponse' }}
          </button>
        </div>
        <h2>Réponse</h2>
        <p class="answer-text">{{ answer.answer }}</p>
        <button class="new-question" type="button" @click="reset">← Poser une autre question</button>
      </article>
    </section>

    <footer class="footer">
      <span>Démonstrateur documentaire, pas un avis juridique.</span>
      <span v-if="source">Une source · {{ source.articles_indexed }} articles indexés</span>
    </footer>
  </main>
</template>
