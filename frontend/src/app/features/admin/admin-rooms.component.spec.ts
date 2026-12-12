import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AdminRoomsComponent } from './admin-rooms.component';
import { environment } from '../../../environments/environment';
import { Room } from '../../core/models/room.model';

describe('AdminRoomsComponent', () => {
  let component: AdminRoomsComponent;
  let fixture: ComponentFixture<AdminRoomsComponent>;
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AdminRoomsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    fixture = TestBed.createComponent(AdminRoomsComponent);
    component = fixture.componentInstance;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('should create and load rooms from the API', () => {
    fixture.detectChanges();

    const mockRooms: Room[] = [
      { id: '1', code: 'S101', building: 'Sciences', capacity: 30, features: ['projector'], camera: true, active: true },
    ];

    const req = http.expectOne(`${environment.apiUrl}/rooms`);
    expect(req.request.method).toBe('GET');
    req.flush(mockRooms);

    expect(component.rooms()).toEqual(mockRooms);
    expect(component.loading()).toBe(false);
  });

  it('should send filters when applyFilters is called', () => {
    fixture.detectChanges();
    http.expectOne(`${environment.apiUrl}/rooms`).flush([]);

    component.filterForm.setValue({ building: 'Sciences', min_capacity: 25, features: 'camera' });
    component.applyFilters();

    const req = http.expectOne(
      (r) => r.url === `${environment.apiUrl}/rooms` && r.params.get('building') === 'Sciences'
    );
    expect(req.request.method).toBe('GET');
    req.flush([]);
  });
});
