;;; Ferry problem

(define (problem ferry-9c-plan-init-state-100-61)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 c8 - car
          p0 p1 p2 p3 p4 p5 p6 p7 - port)

(:init
    (empty)
    (at c0 p1)
    (at c1 p2)
    (at c2 p7)
    (at c3 p3)
    (at c4 p1)
    (at c5 p6)
    (at c6 p2)
    (at c7 p0)
    (at c8 p3)
    (at-ferry p7)
)

(:goal
    (and
        (at c0 p7)
        (at c1 p7)
        (at c2 p3)
        (at c3 p6)
        (at c4 p2)
        (at c5 p6)
        (at c6 p5)
        (at c7 p0)
        (at c8 p3)
    )
)
)
