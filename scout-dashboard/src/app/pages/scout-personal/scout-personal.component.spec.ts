import { ComponentFixture, TestBed } from '@angular/core/testing';

import { ScoutPersonalComponent } from './scout-personal.component';

describe('ScoutPersonalComponent', () => {
  let component: ScoutPersonalComponent;
  let fixture: ComponentFixture<ScoutPersonalComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      declarations: [ScoutPersonalComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(ScoutPersonalComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
