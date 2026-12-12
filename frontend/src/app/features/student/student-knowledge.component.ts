/* Student: academic search + grounded Q&A with citations over the course knowledge base. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { LearningService } from '../../core/services/learning.service';
import { KnowledgeService } from '../../core/services/knowledge.service';
import { Course } from '../../core/models/learning.model';
import { AskResponse, SearchResponse } from '../../core/models/knowledge.model';

@Component({
  selector: 'app-student-knowledge',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Recherche académique</p>
          <h1 class="page-title">Base de connaissances du cours</h1>
          <p class="page-subtitle">
            Recherche hybride (vectorielle + plein texte) dans les supports indexés du cours.
            Les réponses citent leurs sources — sans source, la plateforme refuse de répondre.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="knowledge-error">{{ error() }}</div>
      }

      <div class="card p-5">
        <label class="label">Cours</label>
        <select [value]="selectedCourseId()" (change)="onCourseChange($any($event.target).value)" class="select max-w-md">
          @for (course of courses(); track course.id) {
            <option [value]="course.id">{{ course.code }} — {{ course.title }}</option>
          }
        </select>
      </div>

      <div class="card-pad" data-testid="search-form">
        <div class="flex flex-col gap-2 sm:flex-row">
          <div class="relative flex-1">
            <svg class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="m21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z" /></svg>
            <input
              type="text"
              [value]="query()"
              (input)="query.set($any($event.target).value)"
              placeholder="Rechercher dans les supports du cours…"
              class="input pl-10"
            />
          </div>
          <button (click)="search()" [disabled]="query().length < 2 || searching()" class="btn-secondary">
            {{ searching() ? 'Recherche…' : 'Rechercher' }}
          </button>
          <button (click)="ask()" [disabled]="query().length < 2 || asking()" class="btn-success">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09Z" /></svg>
            {{ asking() ? 'Rédaction…' : 'Demander (avec sources)' }}
          </button>
        </div>
      </div>

      @if (results(); as r) {
        <section class="card" data-testid="search-results">
          <div class="card-header">
            <div>
              <h2 class="section-title">Passages retrouvés</h2>
              <p class="section-subtitle">{{ r.total }} résultat(s) — mode {{ r.mode }} : vectoriel + plein texte (fusion RRF)</p>
            </div>
          </div>
          <div class="card-body space-y-2">
            @for (item of r.items; track item.chunk_id) {
              <div class="rounded-xl border border-ink-200 p-3">
                <div class="mb-1 flex flex-wrap items-center gap-2 text-xs text-ink-500">
                  <span class="badge" [ngClass]="item.channel === 'vector' ? 'badge-blue' : 'badge-slate'">{{ item.channel === 'vector' ? 'vecteur' : 'texte' }}</span>
                  <span class="font-medium text-ink-600">{{ item.document_title }}</span>
                  @if (item.page) { <span>p. {{ item.page }}</span> }
                  <span class="ml-auto font-mono">score {{ item.score | number:'1.0-3' }}</span>
                </div>
                <p class="text-sm leading-relaxed text-ink-700">{{ item.content }}</p>
              </div>
            } @empty {
              <p class="text-sm text-ink-400">Aucun passage trouvé.</p>
            }
          </div>
        </section>
      }

      @if (answer(); as a) {
        <section class="card" data-testid="grounded-answer">
          <div class="card-header">
            <div>
              <h2 class="section-title">Réponse ancrée dans les sources</h2>
              <p class="section-subtitle">Chaque affirmation est adossée à un extrait du cours.</p>
            </div>
            <span class="badge-green"><span class="dot"></span>sourcée</span>
          </div>
          <div class="card-body">
            <p class="whitespace-pre-line text-sm leading-relaxed text-ink-700">{{ a.answer }}</p>
            <h3 class="mb-2 mt-5 text-sm font-bold uppercase tracking-wide text-ink-400">Sources citées</h3>
            <div class="space-y-2">
              @for (citation of a.citations; track citation.chunk_id) {
                <div class="border-l-4 border-mint-400 rounded-r-lg bg-mint-50 p-3 text-sm">
                  <p class="font-semibold text-mint-700">
                    {{ citation.document_title }}@if (citation.page) { — page {{ citation.page }} }
                  </p>
                  <p class="mt-0.5 text-ink-600">{{ citation.snippet }}</p>
                </div>
              }
            </div>
            <p class="mt-4 text-xs text-ink-400">
              Garantie : {{ a.grounding.retrieved_chunks }} passage(s) mobilisé(s) ;
              réponse extraite des sources (jamais inventée sans ancrage).
            </p>
          </div>
        </section>
      }

      @if (refused()) {
        <div class="alert-warn" data-testid="refusal">
          <svg class="h-5 w-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z" /></svg>
          <span>Aucun passage indexé ne correspond : la plateforme refuse de répondre sans source.</span>
        </div>
      }
    </div>
  `,
})
export class StudentKnowledgeComponent implements OnInit {
  private learningService = inject(LearningService);
  private knowledgeService = inject(KnowledgeService);

  readonly courses = signal<Course[]>([]);
  readonly selectedCourseId = signal('');
  readonly query = signal('');
  readonly results = signal<SearchResponse | null>(null);
  readonly answer = signal<AskResponse | null>(null);
  readonly refused = signal(false);
  readonly searching = signal(false);
  readonly asking = signal(false);
  readonly error = signal('');

  ngOnInit(): void {
    this.learningService.listCourses().subscribe((courses) => {
      this.courses.set(courses);
      if (courses.length) this.selectedCourseId.set(courses[0].id);
    });
  }

  onCourseChange(courseId: string): void {
    this.selectedCourseId.set(courseId);
    this.results.set(null);
    this.answer.set(null);
    this.refused.set(false);
  }

  search(): void {
    const courseId = this.selectedCourseId();
    if (!courseId || this.query().length < 2) return;
    this.searching.set(true);
    this.refused.set(false);
    this.knowledgeService.search(courseId, this.query()).subscribe({
      next: (r) => {
        this.results.set(r);
        this.searching.set(false);
      },
      error: () => {
        this.searching.set(false);
        this.error.set('La recherche a échoué.');
      },
    });
  }

  ask(): void {
    const courseId = this.selectedCourseId();
    if (!courseId || this.query().length < 2) return;
    this.asking.set(true);
    this.refused.set(false);
    this.knowledgeService.ask(courseId, this.query()).subscribe({
      next: (a) => {
        this.answer.set(a);
        this.asking.set(false);
        this.results.set(null);
      },
      error: (err) => {
        this.asking.set(false);
        if (err?.error?.error?.code === 'NO_GROUNDED_SOURCES') {
          this.refused.set(true);
          this.answer.set(null);
        } else {
          this.error.set('La question a échoué.');
        }
      },
    });
  }
}
