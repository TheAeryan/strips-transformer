;;; Logistics problem with two packages

(define (problem logistics_0)
(:domain logistics)

(:objects c0 c1 - city
          a0 a1 - airport
          l0 l1 - location
          t0 t1 - truck
          ap - airplane
          p0 p1 - package)

(:init  
    (in-city a0 c0)
    (in-city l0 c0)
    (in-city a1 c1)
    (in-city l1 c1)

    (at t0 a0)
    (at t1 a1)
    (at ap a1)
    (at p0 l1)
    (at p1 l0)
)

;;; When generating traces we don't care about the goal
(:goal
    (and)
)
)