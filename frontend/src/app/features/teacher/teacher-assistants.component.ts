/* Teacher: managed course assistants (LAMB pattern) — configure tutor behaviour. */
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { LearningService } from '../../core/services/learning.service';
import { TutorService } from '../../core/services/tutor.service';
import { Course } from '../../core/models/learning.model';
import { TeacherAssistantView } from '../../core/models/tutor.model';

@Component({
  selector: 'app-teacher-assistants',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-wrap">
      <div class="page-header">
        <div>
          <p class="eyebrow">Pédagogie</p>
          <h1 class="page-title">Assistants pédagogiques</h1>
          <p class="page-subtitle">
            Configurez un tuteur pour un cours : niveau, instructions pédagogiques et capacités autorisées.
            Les étudiants inscrits l'utilisent pour leurs séances de tutorat.
          </p>
        </div>
      </div>

      @if (error()) {
        <div class="alert-error" data-testid="assistant-error">{{ error() }}</div>
      }

      <form (ngSubmit)="create()" class="card grid grid-cols-1 gap-5 p-5 md:grid-cols-2" data-testid="assistant-form">
        <div class="md:col-span-2">
          <h2 class="section-title">Créer un assistant</h2>
          <p class="section-subtitle">Il sera immédiatement disponible pour les étudiants du cours.</p>
        </div>
        <div>
          <label class="label">Cours</label>
          <select [value]="formCourseId()" (change)="formCourseId.set($any($event.target).value)" class="select">
            @for (course of courses(); track course.id) {
              <option [value]="course.id">{{ course.code }} — {{ course.title }}</option>
            }
          </select>
        </div>
        <div>
          <label class="label">Nom de l'assistant</label>
          <input type="text" [value]="formName()" (input)="formName.set($any($event.target).value)" class="input" placeholder="Tuteur SQL" />
        </div>
        <div>
          <label class="label">Niveau</label>
          <select [value]="formLevel()" (change)="formLevel.set($any($event.target).value)" class="select">
            <option value="beginner">Débutant</option>
            <option value="intermediate">Intermédiaire</option>
            <option value="advanced">Avancé</option>
          </select>
        </div>
        <div>
          <label class="label">Capacités autorisées</label>
          <div class="flex flex-wrap gap-3 pt-1 text-sm">
            @for (capability of allCapabilities; track capability) {
              <label class="flex cursor-pointer items-center gap-2 rounded-lg border border-ink-200 px-2.5 py-1.5 transition hover:border-brand-300">
                <input type="checkbox" class="checkbox" [checked]="formCapabilities().includes(capability)" (change)="toggleCapability(capability)" />
                <span class="font-medium text-ink-700">{{ capability }}</span>
              </label>
            }
          </div>
        </div>
        <div class="md:col-span-2">
          <label class="label">Instructions pédagogiques</label>
          <textarea [value]="formInstructions()" (input)="formInstructions.set($any($event.target).value)" rows="2" class="input resize-none" placeholder="Toujours donner un exemple concret de table."></textarea>
        </div>
        <div class="md:col-span-2 flex justify-end">
          <button type="submit" [disabled]="!formName().trim() || creating()" class="btn-primary">
            <svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" /></svg>
            {{ creating() ? 'Création…' : 'Créer l’assistant' }}
          </button>
        </div>
      </form>

      <div class="table-wrap" data-testid="assistant-list">
        <div class="card-header">
          <h2 class="section-title">Assistants configurés</h2>
          <span class="badge-slate">{{ assistants().length }}</span>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>Nom</th>
                <th>Cours</th>
                <th>Niveau</th>
                <th>Capacités</th>
                <th>Socratique</th>
                <th>Actif</th>
              </tr>
            </thead>
            <tbody>
              @for (assistant of assistants(); track assistant.id) {
                <tr>
                  <td class="font-semibold text-ink-900">{{ assistant.name }}</td>
                  <td><span class="badge-blue">{{ assistant.course_code }}</span></td>
                  <td class="capitalize">{{ assistant.difficulty_level }}</td>
                  <td class="text-xs text-ink-500">{{ assistant.allowed_capabilities.join(', ') }}</td>
                  <td>
                    @if (assistant.socratic_mode) {
                      <span class="badge-green">Oui</span>
                    } @else {
                      <span class="badge-slate">Non</span>
                    }
                  </td>
                  <td>
                    <button (click)="toggleActive(assistant)" class="link-action">
                      {{ assistant.active ? 'Désactiver' : 'Activer' }}
                    </button>
                  </td>
                </tr>
              } @empty {
                <tr>
                  <td colspan="6">
                    <div class="empty-state border-0">
                      <div class="empty-icon">
                        <svg class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7"><path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 0 0 2.625.372 9.337 9.337 0 0 0 4.121-.952 4.125 4.125 0 0 0-7.533-2.493M15 19.128v-.003c0-1.113-.285-2.16-.786-3.07M12 6.375a3.375 3.375 0 1 1-6.75 0 3.375 3.375 0 0 1 6.75 0Zm8.25 2.25a2.625 2.625 0 1 1-5.25 0 2.625 2.625 0 0 1 5.25 0Z" /></svg>
                      </div>
                      <p class="text-sm font-semibold text-ink-700">Aucun assistant configuré</p>
                      <p class="text-sm text-ink-500">Créez un assistant avec le formulaire ci-dessus.</p>
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
})
export class TeacherAssistantsComponent implements OnInit {
  private learningService = inject(LearningService);
  private tutorService = inject(TutorService);

  readonly allCapabilities = ['explain', 'quiz', 'socratic', 'exercise'];
  readonly courses = signal<Course[]>([]);
  readonly assistants = signal<TeacherAssistantView[]>([]);
  readonly formCourseId = signal('');
  readonly formName = signal('');
  readonly formLevel = signal('intermediate');
  readonly formInstructions = signal('');
  readonly formCapabilities = signal<string[]>(['explain', 'socratic']);
  readonly creating = signal(false);
  readonly error = signal('');

  ngOnInit(): void {
    this.learningService.listCourses().subscribe((courses) => {
      this.courses.set(courses);
      if (courses.length) this.formCourseId.set(courses[0].id);
    });
    this.load();
  }

  load(): void {
    this.tutorService.listAssistants().subscribe({
      next: (body) => this.assistants.set(body.items),
    });
  }

  toggleCapability(capability: string): void {
    this.formCapabilities.update((list) =>
      list.includes(capability)
        ? list.filter((c) => c !== capability)
        : [...list, capability]
    );
  }

  create(): void {
    const courseId = this.formCourseId();
    const name = this.formName().trim();
    if (!courseId || !name) return;
    this.creating.set(true);
    this.error.set('');
    this.tutorService
      .createAssistant({
        course_id: courseId,
        name,
        difficulty_level: this.formLevel() as 'beginner' | 'intermediate' | 'advanced',
        teaching_instructions: this.formInstructions() || undefined,
        allowed_capabilities: this.formCapabilities(),
        socratic_mode: true,
      })
      .subscribe({
        next: () => {
          this.creating.set(false);
          this.formName.set('');
          this.load();
        },
        error: (err) => {
          this.creating.set(false);
          const code = err?.error?.error?.code;
          this.error.set(
            code === 'ASSISTANT_EXISTS'
              ? 'Un assistant porte déjà ce nom pour ce cours.'
              : code === 'INVALID_CAPABILITY'
                ? 'Capacité inconnue.'
                : 'La création a échoué.'
          );
        },
      });
  }

  toggleActive(assistant: TeacherAssistantView): void {
    this.tutorService
      .updateAssistant(assistant.id, { active: !assistant.active })
      .subscribe({ next: () => this.load() });
  }
}
