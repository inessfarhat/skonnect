import { ComponentFixture, TestBed } from '@angular/core/testing';

import { EmergencyOnsiteComponent } from './emergency-onsite.component';

describe('EmergencyOnsiteComponent', () => {
  let component: EmergencyOnsiteComponent;
  let fixture: ComponentFixture<EmergencyOnsiteComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      declarations: [EmergencyOnsiteComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(EmergencyOnsiteComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
