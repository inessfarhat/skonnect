import { ComponentFixture, TestBed } from '@angular/core/testing';

import { UnitPerformanceComponent } from './unit-performance.component';

describe('UnitPerformanceComponent', () => {
  let component: UnitPerformanceComponent;
  let fixture: ComponentFixture<UnitPerformanceComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      declarations: [UnitPerformanceComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(UnitPerformanceComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
