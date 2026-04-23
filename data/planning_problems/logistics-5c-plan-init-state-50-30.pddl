;;; Logistics problem (5 cities), small

(define (problem logistics-5c-plan-init-state-50-30)
(:domain logistics)

(:objects c0 c1 c2 c3 c4 - city
          a0 a1 a2 a3 a4 - airport
          l00 l10 l20 l30 l40 - location
          t0 t1 t2 t3 t4 - truck
          ap0 - airplane
          p0 p1 p2 p3 p4 - package)

(:init
    (in-city a0 c0)
    (in-city l00 c0)
    (in-city a1 c1)
    (in-city l10 c1)
    (in-city a2 c2)
    (in-city l20 c2)
    (in-city a3 c3)
    (in-city l30 c3)
    (in-city a4 c4)
    (in-city l40 c4)

    (at t0 l00)
    (at t1 a1)
    (at t2 l20)
    (at t3 l30)
    (at t4 l40)

    (at ap0 a4)

    (at p0 l20)
    (at p1 l30)
    (at p2 l00)
    (at p3 a1)
    (at p4 a3)
)

(:goal
    (and
        (at p0 l40)
        (at p1 l20)
        (at p2 l40)
        (at p3 l40)
        (at p4 l20)
    )
)
)
