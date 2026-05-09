import { ComponentFixture, TestBed } from '@angular/core/testing';

import { EmergencyRegionalComponent } from './emergency-regional.component';

describe('EmergencyRegionalComponent', () => {
  let component: EmergencyRegionalComponent;
  let fixture: ComponentFixture<EmergencyRegionalComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      declarations: [EmergencyRegionalComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(EmergencyRegionalComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
